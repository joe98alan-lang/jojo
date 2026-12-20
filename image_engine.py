import os
import random
import requests
import hashlib
import json
import time
from dotenv import load_dotenv
from pathlib import Path
from typing import List, Dict, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed

if os.environ.get("JOJO_TEST") != "1":
    load_dotenv()


def _state_dir() -> Path:
    """Where the sourcing ledgers live.

    JOJO_STATE_DIR is the one sandbox pointer the house already uses
    (studio_agents._state_dir, #63): a test run that files a clip or a query
    into the real ledger changes what the next render believes it has
    already aired. Blank means the shipped default, output/."""
    try:
        _d = (os.getenv("JOJO_STATE_DIR", "") or "").strip()
        if _d:
            return Path(_d)
    except Exception:  # noqa: BLE001
        pass
    return Path(__file__).resolve().parent / "output"


# --- what "the picture matches the words" costs, measured not assumed ------
# These bars decide which footage goes on air, and until today they came from a
# docstring: visual_matcher claimed "random ~0.15", so 0.15 became the reject
# line and 0.20 the pass line. Measured 2026-12-14 on 1200 provably unrelated
# (line, clip) pairs -- real spoken lines from archived videos against 120
# random pool clips -- the unrelated distribution is median 0.191, p90 0.225,
# p95 0.234, p99 0.252, max 0.272. The old 0.15 accepted 92.3% of unrelated
# clips and "pass(>=0.20)" accepted 37.2%: the gate was decorative, which is
# precisely why every visual score stayed green while a window-washing video
# aired a barefoot toddler. 0.25 accepts 1.2% of them.
CLIP_PRESELECT_BAR = 0.20   # bandwidth filter, not a verdict: stays low
CLIP_AIR_BAR = 0.25         # below this the picture does not show the words
CLIP_STRONG_BAR = 0.28      # above the measured worst unrelated pair (0.272)
CLIP_VOID_BAR = 0.14        # the only absolute cut cosine has earned (see below)
# The measured landmarks of the two distributions, from 112 shipped (line, clip)
# pairs whose cut sheets were verified against their own mp4s, against 560
# unrelated pairs from the same pool. Used for LABELS, so a log line says where a
# number sits instead of pretending a verdict it cannot support.
CLIP_CORRECT_P5 = 0.178     # 5th percentile of footage that was right
CLIP_CORRECT_MEDIAN = 0.220  # median of footage that was right
CLIP_UNRELATED_P90 = 0.252  # 90th percentile of footage that was random
# CORRECTION, same day, and it undoes most of the block above. Measured on the
# 112 shipped lines whose clips were still in the pool: the clip that was CORRECT
# for its sentence scores median 0.220 (p5 0.178, min 0.158) and a line against a
# stranger's clip scores median 0.204 (p95 0.264). The two distributions sit on
# top of each other. So a bar at 0.25 destroys 75% of correct footage to catch
# 89% of unrelated -- worse than the 0.15 it replaced, which is why raising it was
# the wrong instinct even though the complaint was right. Full curve, same
# instrument: bar 0.14 kills 0.0% of correct / catches 0.9% of unrelated;
# 0.16 -> 0.9% / 6.6%; 0.18 -> 6.2% / 19.6%; 0.20 -> 23.2% / 45.5%;
# 0.25 -> 75.0% / 89.3%.
# Therefore: cosine may RANK candidates against each other, and it may refuse a
# frame so empty that no sentence could be about it (CLIP_VOID_BAR). It may not
# decide pass/fail on a picture, and no bar in this file is allowed to delete a
# candidate for scoring 0.22.


def _judge_phrase(visual_query: str = "", keyword: str = "",
                  line_text: str = "") -> str:
    """What CLIP compares the picture against for one line (#12).

    The shot beats the caption. "scan the aisle for solid frames" is a
    sentence about a feeling; "used sofa frame upholstery" is a thing a
    camera pointed at. When the script supplied no shot -- the whole template
    bank leaves "visual" out, and an AI line sometimes does too -- the line's
    own multi-word stock keyword IS that shot, so it judges from there
    instead of from the caption. A single-word keyword is not a shot, it is a
    tag, and for those the caption still speaks.

    Pure and never raising, because a sourcing rule nobody can test from
    Windows is a sourcing rule nobody can trust on a Mac.
    """
    try:
        _v = str(visual_query or "").strip()
        if _v:
            return _v
        _k = str(keyword or "").strip()
        if len(_k.split()) >= 2:
            return _k
        return str(line_text or "").strip() or _k
    except Exception:  # noqa: BLE001
        return ""


_MATCH_BOUND = 4000
_MATCH_CACHE = {"stamp": None, "map": {}}
_RANK_DARK_SEEN = set()


def _rank_dark(why: str) -> None:
    """The footage judge could not run. RECORD (B54), once per reason per
    process: eight lines a video must not evict the rows that matter from a
    bounded ledger. Never raises."""
    try:
        if why in _RANK_DARK_SEEN:
            return
        _RANK_DARK_SEEN.add(why)
        from safe_state import guard_unknown as _guD
        _guD("sourcing.footage_judge", "record", str(why)[:160], default=True)
    except Exception:  # noqa: BLE001
        pass


def _match_ledger() -> str:
    return str(_state_dir() / ".clip_matches.jsonl")


def note_clip_matches(scored, line_text: str, tag: str = "") -> None:
    """One row per judged clip: the score the footage earned against the
    spoken line, kept or dropped.

    B62, and it exists because the complaint "the clips don't match" was
    unanswerable: measured 2026-11-11, 90 gate files and 8 cut plans carry no
    score at all, and the only numbers on disk were 9 values in 4 park rows.
    The score was printed and thrown away. RECORD (B54): this measures, it
    never blocks. Never raises."""
    try:
        from safe_state import append_jsonl
        import datetime as _dtM
        _t = _dtM.datetime.now().isoformat(timespec="seconds")
        for _p, _s in (scored or []):
            append_jsonl(_match_ledger(), {
                "time": _t, "file": os.path.basename(str(_p)),
                "match": round(float(_s or 0.0), 3),
                "line": str(line_text or "")[:120],
                "tag": str(tag or "")[:12], "judged": bool(_s)},
                bound=_MATCH_BOUND)
    except Exception:  # noqa: BLE001
        pass


def clip_match_for(path: str, line_text: str = "") -> tuple:
    """(score, basis) for this clip, scoped to the sentence it was judged against.

    clip_match_of() keys on FILE, which is right for sorting candidates inside one
    line but wrong for a cut sheet: the same stock clip can air in two videos
    against two sentences, and the last write wins. Writing that number next to
    this cut's text would be a fabricated measurement -- exactly the failure mode
    that made the archive unreadable. So the sheet records how it knows:
      ("0.312", "measured")            judged against this sentence
      ("0.281", "other-line")           judged, but for a different sentence
      ("not-measured", "unjudged")     the judge never ran on this clip
    Never raises."""
    try:
        _p = _match_ledger()
        want = os.path.basename(str(path))
        key = str(line_text or "").strip().lower()[:60]
        hit = None
        with open(_p, encoding="utf-8", errors="replace") as _f:
            for _ln in _f:
                try:
                    _r = json.loads(_ln)
                except Exception:  # noqa: BLE001
                    continue
                if isinstance(_r, dict) and str(_r.get("file")) == want:
                    hit = _r
        if hit is None:
            return "not-measured", "unjudged"
        _s = round(float(hit.get("match") or 0.0), 3)
        if not hit.get("judged") or not _s:
            return "not-measured", "abstained"
        if not key or str(hit.get("line", "")).strip().lower()[:60].startswith(key[:30]):
            return str(_s), "measured"
        return str(_s), "other-line"
    except Exception:  # noqa: BLE001
        return "not-measured", "unavailable"


def clip_match_of(path: str) -> float:
    """The last measured match for this clip file. 0.0 means UNMEASURED,
    not "bad" -- the caller must not read it as a score of zero. One cached
    read, refreshed when the ledger changes. Never raises."""
    try:
        _p = _match_ledger()
        _st = os.path.getmtime(_p)
        if _MATCH_CACHE["stamp"] != _st:
            _m = {}
            with open(_p, encoding="utf-8", errors="replace") as _f:
                for _ln in _f:
                    try:
                        _r = json.loads(_ln)
                    except Exception:  # noqa: BLE001
                        continue
                    if isinstance(_r, dict) and _r.get("file"):
                        _m[str(_r["file"])] = float(_r.get("match") or 0.0)
            _MATCH_CACHE.update(stamp=_st, map=_m)
        return float(_MATCH_CACHE["map"].get(os.path.basename(str(path)), 0.0))
    except Exception:  # noqa: BLE001
        return 0.0


def print_clip_matches(days: int = 14) -> str:
    """`--footage`: did the pictures answer the words, in numbers.

    The owner's complaint made readable. A row with judged=False is an
    abstain (frame extraction failed), and it is counted separately rather
    than averaged in as a zero. Never raises."""
    try:
        import datetime as _dtF
        _cut = _dtF.datetime.now() - _dtF.timedelta(days=max(1, int(days)))
        _rows = []
        try:
            with open(_match_ledger(), encoding="utf-8",
                      errors="replace") as _f:
                for _ln in _f:
                    try:
                        _r = json.loads(_ln)
                    except Exception:  # noqa: BLE001
                        continue
                    if not isinstance(_r, dict):
                        continue
                    try:
                        _d = _dtF.datetime.fromisoformat(str(_r.get("time")))
                    except Exception:  # noqa: BLE001
                        continue
                    if _d >= _cut:
                        _rows.append(_r)
        except FileNotFoundError:
            return ("no footage scores yet: this build has not judged a clip "
                    "since B62 landed. Run a render, then read this again.")
        _j = [float(r.get("match") or 0.0) for r in _rows if r.get("judged")]
        _dark = len(_rows) - len(_j)
        _out = [f"Footage match, last {days} day(s): {len(_rows)} clip(s) "
                f"judged against their spoken line, {_dark} unmeasured."]
        if not _j:
            _out.append("  nothing was measured -- that is not a clean "
                        "channel, it is a dark instrument.")
            return "\n".join(_out)
        _j.sort()
        _mean = sum(_j) / len(_j)
        _med = _j[len(_j) // 2]
        # Landmarks from the measured distributions, not vibes. 0.22 used to be
        # printed as "weak" -- it is also the MEDIAN of clips that were visually
        # right for their own sentence, so the word accused good footage.
        _weak = sum(1 for s in _j if s < CLIP_CORRECT_P5)
        _bad = sum(1 for s in _j if s < CLIP_VOID_BAR)
        _out.append(f"  mean {_mean:.3f}  median {_med:.3f}  "
                    f"best {_j[-1]:.3f}  worst {_j[0]:.3f}")
        _out.append(f"  under {CLIP_CORRECT_P5} (below where correct footage "
                    f"starts): {_weak}/{len(_j)} ({100.0 * _weak / len(_j):.0f}%)   "
                    f"under {CLIP_VOID_BAR} (flat frame): {_bad}/{len(_j)} "
                    f"({100.0 * _bad / len(_j):.0f}%)")
        _worst = sorted((r for r in _rows if r.get("judged")),
                        key=lambda r: float(r.get("match") or 0.0))[:5]
        if _worst:
            _out.append("  worst lines (the picture the viewer actually saw):")
            for _r in _worst:
                _out.append(f"   {float(_r.get('match') or 0.0):.3f}  "
                            f"{str(_r.get('line') or '')[:64]}")
        return "\n".join(_out)
    except Exception as _eF:  # noqa: BLE001
        return f"footage report unreadable: {_eF}"


_QUERY_STOP = frozenset("""a an the your my our their his her its and or of to
in on at with is are be this that these those you i we they it as by how what
why""".split())


def _clean_query(q: str) -> str:
    """One stock-search query, cleaned of the salad the builder leaves in it.

    Measured 2026-11-11 on output/.query_memory.json: 500 queries, 59 with a
    repeated word, 27 carrying stopwords, 197 five words or longer -- e.g.
    "washing car phone washing cars your". A vendor search engine reads that
    as five weak constraints instead of one strong picture, and the pool that
    comes back is generic. Repeated words and function words are removed,
    order is kept, and the query is capped at six words. "for sale" survives:
    "for" is not in the stop list because it is half of a real stock phrase.
    Pure and never raising."""
    try:
        _seen, _out = set(), []
        for _w in str(q or "").lower().split():
            _w = _w.strip(".,;:!?\"'()[]")
            if not _w or _w in _seen or _w in _QUERY_STOP:
                continue
            _seen.add(_w)
            _out.append(_w)
            if len(_out) >= 6:
                break
        return " ".join(_out)
    except Exception:  # noqa: BLE001
        return str(q or "")


class VideoSourcingSystem:
    def __init__(self, assets_folder=None):
        if assets_folder is None:
            assets_folder = str(Path(__file__).resolve().parent / "assets" / "videos")
        self.assets_folder = assets_folder
        self.api_key = os.getenv("PEXELS_API_KEY")
        self.pixabay_key = os.getenv("PIXABAY_API_KEY", "")
        self.cache_file = os.path.join(assets_folder, ".cache_index.json")
        self.cache = self._load_cache()
        # path -> {id, query, poster}: traceability + review screen
        self.clip_meta = {}
        self._self_repair_history()  # frozen ledger: drop test pollution on boot

        if not os.path.exists(self.assets_folder):
            os.makedirs(self.assets_folder)
    
    def _load_cache(self) -> Dict:
        if os.path.exists(self.cache_file):
            try:
                with open(self.cache_file, 'r', encoding="utf-8") as f:
                    return json.load(f)
            except (OSError, ValueError):
                pass
        return {"downloads": {}, "keywords": {}}

    def _save_cache(self) -> bool:
        from safe_state import write_json
        return write_json(self.cache_file, self.cache)
    
    def _history_file(self) -> str:
        from pathlib import Path as _P
        return str(_state_dir() / ".clip_history.json")

    def _load_history(self) -> Dict:
        # Atomic ledger first: plain open tears under server+render
        # contention (proven 10/10: ban + prefilter both saw empty
        # history mid-storm while calm probes read 446KB fine).
        # safe_state = locks + temp+replace + fsync. Plain stays
        # as compat fallback only.
        try:
            p = self._history_file()
            try:
                from safe_state import read_json as _ssR
                _d = _ssR(p, None)
                if isinstance(_d, dict):
                    return _d
            except Exception:  # noqa: BLE001
                pass
            if os.path.exists(p):
                with open(p, encoding="utf-8") as f:
                    data = json.load(f)
                return data if isinstance(data, dict) else {}
        except Exception:  # noqa: BLE001
            pass
        return {}

    def _save_history(self, hist: Dict) -> None:
        # Atomic write first: plain "w" truncates-then-writes, and any
        # concurrent reader tears (see _load_history). Same storm proof.
        try:
            from safe_state import write_json as _ssW
            if _ssW(self._history_file(), hist):
                return
        except Exception:  # noqa: BLE001
            pass
        try:
            with open(self._history_file(), "w", encoding="utf-8") as f:
                json.dump(hist, f)
        except Exception:  # noqa: BLE001
            pass

    def _self_repair_history(self) -> None:
        """Frozen-ledger guard: drop test/uniq pollution, never real videos.
        Runs once per boot. Never raises, logs what it cleaned."""
        try:
            hist = self._load_history()
            if not hist:
                return
            bad = [k for k, v in hist.items()
                   if ".uniqtest" in k or ".uniq" in k
                   or "test_" in os.path.basename(k).lower()
                   or str((v or {}).get("topic", "")).lower().startswith("test")]
            if bad:
                for k in bad:
                    hist.pop(k, None)
                self._save_history(hist)
                print(f"  Ledger self-repair: dropped {len(bad)} test-polluted entr(ies).")
        except Exception:  # noqa: BLE001
            pass

    def vacuum_history(self, max_kb: int = 500) -> dict:
        """J-1 vacuum: compact the clip ledger when fat. Rows older than
        90d keep file/hash/shipped (SHA kept, text dropped — topic,
        poster, source go). Tombstoned test rows keep their marker but
        lose the shipped flag (never ban). Tombstones, never deletes:
        every key survives. Returns {rows, compacted, kb}. Never raises.
        """
        import time as _tV
        _out = {"rows": 0, "compacted": 0, "kb": 0.0}
        try:
            _t0 = _tV.time()
            hist = self._load_history()
            _out["rows"] = len(hist)
            try:
                _out["kb"] = round(os.path.getsize(
                    self._history_file()) / 1024, 1)
            except Exception:  # noqa: BLE001
                pass
            _out["load_s"] = round(_tV.time() - _t0, 2)
            if _out["kb"] < max_kb:
                return _out
            from content_gen import is_test_waste as _wV
            _cut = _tV.time() - 90 * 86400
            _n = 0
            for _k, _v in hist.items():
                try:
                    if not isinstance(_v, dict):
                        continue
                    if _wV(str(_v.get("topic", ""))):
                        _v["shipped"] = False
                        _v["tombstoned"] = True
                        _n += 1
                        continue
                    _t = float(_v.get("time", 0) or 0)
                    if _t and _t < _cut:
                        for _drop in ("topic", "poster", "source",
                                      "license", "thumbnail"):
                            _v.pop(_drop, None)
                        _v["compacted"] = True
                        _n += 1
                except Exception:  # noqa: BLE001
                    continue
            if _n:
                self._save_history(hist)
            _out["compacted"] = _n
            try:
                _out["kb"] = round(os.path.getsize(
                    self._history_file()) / 1024, 1)
            except Exception:  # noqa: BLE001
                pass
            return _out
        except Exception:  # noqa: BLE001
            return _out

    @staticmethod
    def _dhash(path: str):
        """64-bit perceptual hash of a clip's middle frame. Same pixels (even
        re-encoded under a new filename) hash within a few bits — the ban
        that ID-tracking could never enforce. None on failure (abstain)."""
        import tempfile as _tf
        try:
            from PIL import Image as _Image
            from proc import run as _run
            tmp = _tf.mktemp(suffix=".png")
            try:
                _run(["ffmpeg", "-y", "-ss", "1.0", "-i", path,
                      "-vframes", "1", "-s", "9x8", tmp], timeout=30)
                px = list(_Image.open(tmp).convert("L").getdata())
            finally:
                try:
                    os.remove(tmp)
                except Exception:  # noqa: BLE001
                    pass
            bits = 0
            for y in range(8):
                row = px[y * 9:(y + 1) * 9]
                for x in range(8):
                    bits = (bits << 1) | (1 if row[x] > row[x + 1] else 0)
            return bits
        except Exception:  # noqa: BLE001
            return None

    @staticmethod
    def _ham(a: int, b: int) -> int:
        return bin(a ^ b).count("1")

    def _ban_repeats(self, paths: List[str], topic: str):
        """Drop clips any previous video already showed (exact path OR
        dhash within 6 bits = same pixels, new filename). Same-topic is
        exempt ONLY for unshipped entries (resume/retry of a failed run
        must reuse its clips). Anything marked shipped bans forever, same
        topic or not — aired footage never airs twice. Returns
        (kept, banned_count). Never raises."""
        try:
            hist = self._load_history()
            if not hist:
                # Empty ledger: first run ever (no history file) passes.
                # But a PRESENT-yet-unreadable ledger retries first: the
                # 346KB file under server+render contention tripped
                # fail-closed once (proven 01:29) on a transient read.
                # A genuinely tiny file ({}) is a valid empty ledger and
                # passes; a MEATY-but-unparseable file fails closed.
                try:
                    import time as _tR
                    _hf = self._history_file()
                    if os.path.exists(_hf) and os.path.getsize(_hf) > 2:
                        for _try in range(3):
                            _tR.sleep(0.5 * (_try + 1))
                            hist = self._load_history()
                            if hist:
                                break
                        if not hist:
                            raise RuntimeError("history file unreadable")
                except RuntimeError:
                    raise
                except Exception as _eR:  # noqa: BLE001
                    # Retry machinery itself faulted (locked file stat,
                    # missing helper): same law as below — unreadable
                    # history bans everything, never nothing. The old
                    # `pass + return paths, 0` sailed shipped clips
                    # through pre-render while post-merge convicted them
                    # (proven: identical basenames banned post-merge after
                    # passing pre-render under serve+render contention).
                    try:
                        from failreceipt import emit as _emitR2
                        _emitR2("footage",
                                f"history-retry-fault: {_eR}",
                                "fail-closed-empty", -1.0, "")
                    except Exception:  # noqa: BLE001
                        pass
                    return [], len(paths)
                # Recovered by retry, or genuinely empty ledger (first run:
                # tiny/missing file skips retries with hist falsy): fall
                # through to the ban below. Empty bans nothing; recovered
                # MUST be checked — returning unchecked here once sailed
                # 5 shipped clips past pre-render while post-merge
                # convicted them (proven 10/10: identical basenames).
                pass
            kept = []
            banned = 0
            # Basename pre-pass (F9 follow-up): pool filenames embed the
            # source ID (px126946, 37116344), so equal basenames mean
            # equal bytes even across directories, re-downloads, or
            # dhash outages. No ffmpeg needed, no silent-keep when the
            # hasher hiccups. Proven: 2 shipped clips re-aired while
            # abspath+dhash paths both stayed quiet.
            try:
                # G-1: test-topic rows never ban. A probe render marked
                # real footage shipped:true — the tombstone un-bans it:
                # waste topics read as unshipped, always.
                from content_gen import is_test_waste as _wB
                _shipped_base = set()
                for k, v in hist.items():
                    try:
                        if isinstance(v, dict) and v.get("shipped") and \
                                not _wB((v or {}).get("topic", "")):
                            _shipped_base.add(os.path.basename(k))
                    except Exception:  # noqa: BLE001
                        continue
            except Exception:  # noqa: BLE001
                _shipped_base = set()
            for p in paths:
                try:
                    if os.path.basename(p) in _shipped_base:
                        banned += 1
                        continue
                except Exception:  # noqa: BLE001
                    pass
                ap = os.path.abspath(p)
                ent = hist.get(ap)
                # G-1: a waste-topic entry bans nothing, even flagged
                # shipped — probe renders don't own footage.
                try:
                    from content_gen import is_test_waste as _wE
                    _waste_ent = bool(ent) and _wE((ent or {}).get(
                        "topic", ""))
                except Exception:  # noqa: BLE001
                    _waste_ent = False
                if ent and not _waste_ent and (
                        ent.get("topic") != topic or ent.get("shipped")):
                    banned += 1
                    continue
                h = None
                if ent and ent.get("hash") is not None:
                    h = ent["hash"]
                else:
                    h = self._dhash(ap)
                dup = False
                if h is not None:
                    for op, oe in hist.items():
                        if op == ap:
                            continue
                        if oe.get("topic") == topic and not oe.get("shipped"):
                            continue
                        oh = oe.get("hash")
                        if oh is not None and self._ham(h, oh) <= 6:
                            dup = True
                            break
                if dup:
                    banned += 1
                else:
                    kept.append(p)
            if banned:
                print(f"  Repeat ban: {banned} clip(s) already shown in "
                      f"earlier videos — dropped before render.")
                try:
                    from failreceipt import emit_note as _emitB
                    _names = ",".join(os.path.basename(p)
                                        for p in paths if p not in kept)
                    _emitB("footage",
                           f"pre-render ban x{banned}", _names[:200],
                           -1.0, str(topic or "")[:80])
                except Exception:  # noqa: BLE001
                    pass
            return kept, banned
        except Exception as e:  # noqa: BLE001
            # F9 amendment (fail-closed): a history-load failure used to
            # return everything UN-banned, silently. No clips rather than
            # possibly-repeated clips; the line aborts honestly downstream.
            try:
                from failreceipt import emit as _emitB
                _emitB("footage", f"history-unreadable: {e}",
                       "fail-closed-empty", -1.0, "")
            except Exception:  # noqa: BLE001
                pass
            return [], len(paths)

    @classmethod
    def ban_aired(cls, paths: List[str], topic: str = "",
                  aired_by_name: bool = False):
        """The shipped-clip law for callers that never touch the stock APIs.
        Builds the owner WITHOUT __init__: constructing the sourcing system
        reads the download cache and self-repairs the ledger, work that belongs
        to a download lane and not to a question about history.
        Returns (kept, banned_count); never raises. Empty kept with banned>0
        means the ledger could not be read, which the law says is a ban of
        everything rather than a pass of anything.

        `aired_by_name` mirrors the law that actually judges the result:
        quality_gate._repeat_scan convicts a cut when its BASENAME matches a
        SHIPPED ledger row. A source-side law wider than the law that judges it
        starves the lane — measured 2026-12-16 on the live ledger, the full
        download-lane rule refused 381 of 400 pool files, because it also bans
        unshipped rows reserved for another topic and decodes a perceptual hash
        of every candidate. Of 5,174 pool files, 3,290 have never aired. The
        demonstration lane binds footage line by line and must keep real
        choices, so it asks the aired question only.
        """
        _pl = [str(p) for p in (paths or [])]
        try:
            owner = cls.__new__(cls)
            if not aired_by_name:
                return owner._ban_repeats(_pl, str(topic or ""))
            _hf = owner._history_file()
            # Captured BEFORE the read: safe_state.read_json rotates a corrupt
            # file to .corrupt.1 as its self-heal, so asking the path whether it
            # exists afterwards always answers "no" -- and an honest-looking
            # "nothing has aired yet" would air a repeat off a torn ledger.
            _was_there = os.path.exists(_hf) and os.path.getsize(_hf) > 2
            hist = owner._load_history()
            if not hist and _was_there:
                # Present-but-unreadable is not "nothing has aired": an empty
                # dict read off a torn file must never air a repeat.
                print(f"  Repeat ban: the shipped ledger at {_hf} could not be "
                      f"read — dropping all {len(_pl)} candidate(s).")
                return [], len(_pl)
            try:
                from content_gen import is_test_waste as _wB
            except Exception:  # noqa: BLE001
                _wB = lambda _t: False  # noqa: E731
            _bases = set()
            for k, v in (hist or {}).items():
                try:
                    if isinstance(v, dict) and v.get("shipped") and not \
                            _wB((v or {}).get("topic", "")):
                        _bases.add(os.path.basename(k))
                except Exception:  # noqa: BLE001
                    continue
            kept = [p for p in _pl if os.path.basename(p) not in _bases]
            banned = len(_pl) - len(kept)
            if banned:
                print(f"  Aired-footage ban: {banned} clip(s) already shown in "
                      f"shipped videos — refused before they are bound.")
            return kept, banned
        except Exception as e:  # noqa: BLE001
            print(f"  Repeat ban: the ledger could not be consulted ({e})"
                  " — dropping every candidate rather than airing a guess.")
            return [], len(_pl)

    def mark_shipped_for_final(self, final_path: str) -> int:
        """Mark a late upload's clips as aired. Reads <stem>_cuts.json
        src basenames and flips matching ledger rows to shipped. For
        uploads that happen after the render (portal, crew, retry).
        Exports clip_licenses.json (paper trail per clip). Returns rows
        flipped. Never raises."""
        try:
            import json as _js
            _stem = os.path.splitext(str(final_path or ""))[0]
            _cf = _stem + "_cuts.json"
            if not os.path.exists(_cf) and _stem.endswith("_final"):
                _cf = _stem[:-len("_final")] + "_cuts.json"
            _cd = _js.loads(open(_cf, encoding="utf-8").read())
            _bases = {str(_c.get("src", "")).strip()
                        for _c in _cd.get("cuts", [])}
            _bases = {os.path.basename(b) for b in _bases if b}
            if not _bases:
                return 0
            hist = self._load_history()
            n = 0
            for k, v in hist.items():
                try:
                    if os.path.basename(k) in _bases and not (
                            v or {}).get("shipped"):
                        hist[k]["shipped"] = True
                        n += 1
                except Exception:  # noqa: BLE001
                    continue
            if n:
                self._save_history(hist)
                try:
                    self.export_licenses()
                except Exception:  # noqa: BLE001
                    pass
            return n
        except Exception:  # noqa: BLE001
            return 0

    def export_licenses(self) -> str:
        """Paper trail per clip: path + photographer + source + license
        + shipped flag, exported to output/clip_licenses.json. The
        answer to 'who shot it and may we show it'. Never raises."""
        import json as _jsL
        try:
            hist = self._load_history()
            _rows = []
            for _k, _v in hist.items():
                try:
                    _v = _v or {}
                    _rows.append({
                        "file": os.path.basename(str(_k)),
                        "photographer": str(_v.get("photographer", "")),
                        "source": str(_v.get("source", "")),
                        "license": str(_v.get("license", "")),
                        "topic": str(_v.get("topic", ""))[:60],
                        "shipped": bool(_v.get("shipped", False))})
                except Exception:  # noqa: BLE001
                    continue
            _p = os.path.join(os.path.dirname(
                os.path.abspath(__file__)), "output", "clip_licenses.json")
            with open(_p, "w", encoding="utf-8") as _f:
                _f.write(_jsL.dumps({"clips": _rows,
                                     "count": len(_rows)}, indent=1))
            return _p
        except Exception:  # noqa: BLE001
            return ""

    def _mark_shipped(self, paths: List[str]) -> None:
        """Flag ledger entries as aired (called only after the final mp4
        exists). Shipped clips ban forever, even on same-topic reruns."""
        try:
            hist = self._load_history()
            changed = False
            for p in paths:
                ap = os.path.abspath(p)
                if ap in hist and not hist[ap].get("shipped"):
                    hist[ap]["shipped"] = True
                    changed = True
            if changed:
                self._save_history(hist)
                try:
                    self.export_licenses()
                except Exception:  # noqa: BLE001
                    pass
        except Exception:  # noqa: BLE001
            pass

    def _record_history(self, paths: List[str], topic: str) -> None:
        """Ledger every shipped clip (path + fingerprint + topic). Lazy
        hashing: only files missing a fingerprint pay one ffmpeg probe."""
        try:
            # Batch lock: test/debug runs must never pollute the real ledger.
            t = (topic or "").lower()
            if t.startswith("test") or ".uniqtest" in t:
                return
            if any(".uniqtest" in p or "test_" in os.path.basename(p).lower()
                   for p in paths):
                return
            hist = self._load_history()
            import time as _tm
            changed = False
            for p in paths:
                ap = os.path.abspath(p)
                ent = hist.get(ap) or {}
                if ent.get("hash") is None:
                    ent["hash"] = self._dhash(ap)
                    changed = True
                ent["topic"] = topic
                ent["time"] = _tm.time()
                ent.setdefault("shipped", False)
                # Paper trail: photographer + source ride the ledger row
                # (clip_licenses.json exports it). Model-release flags
                # live with providers; we record what they assert.
                try:
                    _cm = (self.clip_meta or {}).get(p, {}) or {}
                    if _cm.get("photographer"):
                        ent["photographer"] = str(
                            _cm.get("photographer"))[:80]
                    if _cm.get("author_url"):
                        ent["author_url"] = str(_cm.get("author_url"))[:160]
                    ent["source"] = str(_cm.get("source",
                                               "pexels"))[:16]
                    ent["license"] = "stock-commercial (provider terms)"
                except Exception:  # noqa: BLE001
                    pass
                hist[ap] = ent
                changed = True
            # bound file size: drop UNSHIPPED entries older than 120 days.
            # Shipped entries ban forever — pruning them re-airs old footage
            # (the repeat-clips complaint). Shipped hashes are tiny; the file
            # stays small (2000 clips ≈ 200KB). Never prune aired memory.
            try:
                cutoff = _tm.time() - 120 * 86400
                for k in [k for k, v in hist.items()
                          if (v.get("time") or 0) < cutoff
                          and not v.get("shipped")]:
                    del hist[k]
            except Exception:  # noqa: BLE001
                pass
            if changed:
                self._save_history(hist)
        except Exception:  # noqa: BLE001
            pass

    def _get_cache_key(self, keyword: str, count: int) -> str:
        return hashlib.md5(f"{keyword}:{count}".encode()).hexdigest()[:16]

    def _get_cached_paths(self, keyword: str, count: int) -> Optional[List[str]]:
        cache_key = self._get_cache_key(keyword, count)
        if cache_key in self.cache.get("downloads", {}):
            cached = self.cache["downloads"][cache_key]
            existing = [p for p in cached["paths"] if os.path.exists(p)]
            if len(existing) >= count:
                return existing[:count]
        return None
    
    # Pexels reports up to ~8000 videos per query and pages don't overlap,
    # so page rotation + used-clip tracking = effectively inexhaustible variety.
    MAX_USED_IDS = 5000

    # Niche anchor: appended to the primary query so vague words can't drift
    # ("growth" + fitness = muscles, never plants).
    NICHE_ANCHOR = {"finance": "money", "business": "business",
                    "tech": "technology", "fitness": "fitness",
                    "motivation": "success", "food": "food",
                    "movies": "cinematic", "stories": "dark moody",
                    "auto": "car", "travel": "travel",
                    "psychology": "brain", "history": "ancient history",
                    "sports": "football stadium", "people": "portrait",
                    "animals": "wildlife", "facts": "objects close up",
                    "culture": "tradition festival"}

    # Audience visuals: who the video is FOR must be SEEN. "Teenager" topics
    # with office-only queries render 0.13-0.19 CTA mismatches (proven 09-16).
    # Normalized audience (articles stripped) leads every query list globally.
    AUDIENCE_VISUALS = {
        "teenager": ["teenager smartphone", "teenage student laptop",
                     "teen working desk"],
        "teen": ["teenager smartphone", "teenage student laptop",
                 "teen working desk"],
        "beginner": ["beginner tutorial desk", "person learning laptop",
                     "first job young adult"],
        "beginners": ["beginner tutorial desk", "person learning laptop",
                      "first job young adult"],
        "women": ["woman entrepreneur laptop", "woman small business"],
        "woman": ["woman entrepreneur laptop", "woman small business"],
        "men": ["man workshop tools", "man business owner"],
        "mom": ["mom home office laptop", "parent family budget"],
        "student": ["student studying laptop", "college desk notes"],
        "students": ["student studying laptop", "college desk notes"],
        "senior": ["senior using tablet", "older adult laptop"],
        "retiree": ["retired couple planning", "senior using tablet"],
    }

    @staticmethod
    def _norm_audience(aud: str) -> str:
        import re as _re
        a = (aud or "").lower().strip()
        a = _re.sub(r"^(a|an|the)\s+", "", a)
        return a.strip()

    def _audience_visuals(self, aud_norm: str) -> list:
        """The visual pool for an audience PHRASE.

        The pool is keyed by singular tokens ("teen", "mom", "student") while
        parse_topic hands back phrases ("Teenagers", "Busy Moms"), so the
        plain dict lookup this replaced missed every plural audience: measured
        2026-11-03, "Side Hustles for Teenagers" resolved to no pool at all --
        which is the office-B-roll path the audience lead was written to stop.
        The head noun (last word) wins, and one is not a bug.
        """
        try:
            if not aud_norm:
                return []
            _hit = self.AUDIENCE_VISUALS.get(aud_norm)
            if _hit:
                return list(_hit)
            _keys = list(self.AUDIENCE_VISUALS.keys())
            for _w in reversed(aud_norm.split()):
                _ws = _w.rstrip("s")
                for _k in _keys:
                    if _w == _k or _ws == _k.rstrip("s"):
                        return list(self.AUDIENCE_VISUALS[_k])
        except Exception:  # noqa: BLE001
            pass
        return []

    # Abstract single words are metaphor magnets ("confidence" returns a
    # superhero pushing a shopping cart — shipped live, proven). They must
    # never reach stock alone: replaced by concrete niche visuals, demoted
    # to quarantined extras at best.
    ABSTRACT_WORDS = {
        "confidence", "confident", "identify", "success", "successful",
        "mindset", "freedom", "dream", "dreams", "believe", "belief",
        "power", "powerful", "energy", "inspire", "inspiration",
        "motivate", "focus", "growth", "wealth", "rich", "happy",
        "happiness", "fear", "fearless", "brave", "courage", "hope",
        "faith", "destiny", "future", "journey", "vision", "passion",
        "grit", "hustle", "grind", "winner", "winning", "champion",
        "hero", "magic", "miracle", "secret", "powerful",
        "understand", "understanding", "review", "structure",
        "transactions", "transaction", "learn", "learning", "basics",
        "regular", "comment", "check", "track", "manage", "guide",
    }

    # Arabic-to-English keyword mapping for Pexels search.
    # Pexels indexes English metadata; Arabic queries return poor results.
    # Map Arabic script keywords -> English search terms.
    AR_KEYWORDS = {
        # Finance / Money
        "مال": "money", "فلوس": "cash", "ثروة": "wealth", "استثمار": "investment",
        "دخل": "income", "أرباح": "profit", "توفير": "saving", "ميزانية": "budget",
        "بنك": "bank", "قرض": "loan", "فائدة": "interest", "أسهم": "stocks",
        "عملة": "currency", "تداول": "trading", "محفظة": "portfolio",
        # Business / Entrepreneurship
        "عمل": "business", "شركة": "company", "ريادة": "entrepreneurship",
        "مشروع": "startup", "مؤسسة": "enterprise", "علامة تجارية": "brand",
        "تسويق": "marketing", "مبيعات": "sales", "عميل": "client", "نمو": "growth",
        "استراتيجية": "strategy", "خطة": "plan", "هدف": "goal", "نجاح": "success",
        # Technology / AI
        "تقنية": "technology", "ذكاء اصطناعي": "artificial intelligence",
        "برمجة": "programming", "كود": "code", "تطبيق": "app", "منصة": "platform",
        "خوارزمية": "algorithm", "بيانات": "data", "سحابة": "cloud",
        "أمن سيبراني": "cybersecurity", "بلوكتشين": "blockchain", "ويب3": "web3",
        # Personal Development / Productivity
        "تطوير ذات": "self improvement", "إنتاجية": "productivity", "عادات": "habits",
        "روتين": "routine", "تركيز": "focus", "إدارة وقت": "time management",
        "أهداف": "goals", "تحفيز": "motivation", "عقلية": "mindset",
        "تعلم": "learning", "مهارة": "skill", "تدريب": "training",
        # Fitness / Health
        "لياقة": "fitness", "رياضة": "exercise", "جيم": "gym", "تمارين": "workout",
        "عضلات": "muscle", "وزن": "weight", "تغذية": "nutrition", "صحة": "health",
        "ركض": "running", "يوغا": "yoga", "مشي": "walking",
        # Lifestyle / General
        "منزل": "home", "مكتب": "office", "هاتف": "phone", "كمبيوتر": "computer",
        "سيارة": "car", "سفر": "travel", "عائلة": "family", "أطفال": "children",
        "زواج": "marriage", "طبخ": "cooking", "طعام": "food", "قهوة": "coffee",
        # Abstract / Metaphor (map to concrete visuals)
        "نجاح": "success business", "حرية": "freedom lifestyle", "ثروة": "wealth money",
        "سعادة": "happiness lifestyle", "حلم": "dream achievement", "هدف": "goal setting",
        "قوة": "strength fitness", "شجاعة": "courage action", "أمل": "hope sunrise",
        "مستقبل": "future vision", "رحلة": "journey roadmap", "شغف": "passion work",
    }

    # Synonym expansion: each query fans out, so pools never look samey.
    QUERY_SYNONYMS = {
        "office": ["workspace", "coworking"],
        "money": ["cash", "finance"],
        "business": ["startup", "entrepreneur"],
        "laptop": ["computer", "notebook desk"],
        "phone": ["smartphone", "mobile"],
        "gym": ["fitness", "workout"],
        "food": ["cooking", "meal"],
        "city": ["downtown", "skyline"],
        "team": ["meeting", "colleagues"],
        "chart": ["graph", "analytics"],
        "movie": ["film", "cinema"],
        "actor": ["film set", "premiere"],
    }

    # Single generic words drift (a "wealth" query can return anything,
    # anywhere). Specific = derived from the line keyword or the topic.
    def build_queries(self, keyword: str, extra_queries, topic: str = "",
                        niche: str = "", section: str = "",
                        visual_query: str = "", line_text: str = ""):
        """Ranked (specific, generic) query lists, most relevant first.

        Specific: the line's VISUAL phrase (what the camera must see), then
        niche-anchored line keyword ("muscle growth fitness"),
        keyword+topic terms, geo/audience queries, multi-word extras
        overlapping the topic, keyword synonyms.
        Generic (quarantined): single words and extras matching neither the
        line nor the topic. Used only to fill shortfalls, never by default.

        B64: nothing leaves here as one word. 84 of 576 lines in the archive
        were searched with a single word ("follow", "under", "numbering"),
        which asks a stock engine for anything at all. Every query is shaped
        to a subject plus a detail before it can reach a vendor."""
        from content_gen import parse_topic
        # Translate Arabic keywords to English for Pexels search
        # Pexels metadata is English; Arabic queries return poor results.
        _kw = keyword or ""
        _kw_low = _kw.lower().strip()
        # Detect Arabic script
        import re as _reAR
        _has_ar = bool(_reAR.search(r"[\u0600-\u06FF]", _kw))
        if _has_ar:
            # Translate Arabic keyword to English search terms
            _translated = []
            for _word in _kw.split():
                _w_low = _word.lower()
                if _w_low in self.AR_KEYWORDS:
                    _translated.append(self.AR_KEYWORDS[_w_low])
                else:
                    _translated.append(_word)
            _search_kw = " ".join(_translated) if _translated else _kw
            # Also translate topic if it has Arabic
            _topic = topic or ""
            if bool(_reAR.search(r"[\u0600-\u06FF]", _topic)):
                _topic_translated = []
                for _w in _topic.split():
                    _w_low = _w.lower()
                    if _w_low in self.AR_KEYWORDS:
                        _topic_translated.append(self.AR_KEYWORDS[_w_low])
                    else:
                        _topic_translated.append(_w)
                topic = " ".join(_topic_translated) if _topic_translated else _topic
        else:
            _search_kw = _kw
        parsed = parse_topic(topic or _search_kw)
        core = parsed["core"]
        topic_words = set((core + " " + parsed["audience"] + " "
                           + parsed["geo"]).lower().split())
        kw_words = set(_search_kw.lower().split())
        anchor = self.NICHE_ANCHOR.get((niche or "").lower(), "")

        aud_norm = self._norm_audience(parsed["audience"])
        aud_visuals = self._audience_visuals(aud_norm)
        # Abstract guard: a lone metaphor word ("confidence", "identify")
        # returns superheroes, not footage. Swap it for a concrete niche
        # visual; the abstract word survives only as a quarantined extra.
        _kw_low = (_search_kw or "").lower().strip()
        _abstract_hit = (_kw_low in self.ABSTRACT_WORDS
                         and len(_kw_low.split()) == 1)
        if _abstract_hit and anchor:
            _search_kw = f"{anchor} professional working"
        # Audience leads globally: who it's for is searched FIRST, so a
        # teenager topic can never render office-only B-roll again.
        # What the camera must SEE leads the queue. A bare 2-word keyword is a
        # caption tag, not a shot list: "thrift aisle" bought a supermarket
        # produce bin and "flip routine" bought a man standing in a field
        # (proven render 10, 6 of 8 lines off-subject). The visual phrase
        # outranks even the audience visuals, which for Business resolve to
        # generic office footage nobody asked for.
        specific = []
        _vq = (visual_query or "").strip()
        if len(_vq.split()) >= 2 and _vq.lower() != _kw_low:
            specific.append(_vq)
            if core and core.lower() not in _vq.lower():
                specific.append(f"{_vq} {core}")
        # 2026-11-03 (#12): the line's OWN words lead the queue whenever they
        # are already a shot. Every template line ships without a "visual"
        # key, so until now the first query for all eight of them was the
        # same audience visual -- "business professional office" -- and one
        # shared pool served the whole script. That is the mechanism behind
        # qa_engine.cross_match reporting 5 of 8 lines in render 16 wearing
        # another line's words: the footage was never asked to be about THIS
        # sentence. A concrete multi-word keyword ("research laptop screen")
        # is that ask. A single abstract word is not, so those lines keep
        # the audience-first order the teenager-topic fix established.
        _kw_is_shot = (len(_search_kw.split()) >= 2
                       and _kw_low not in self.ABSTRACT_WORDS)
        if _kw_is_shot:
            specific.append(_search_kw)
            specific += list(aud_visuals)
        else:
            specific += list(aud_visuals) + [_search_kw]
        if anchor and anchor not in keyword.lower():
            specific.append(f"{keyword} {anchor}")
        if section == "cta" and anchor:
            # CTA lines ("follow", "link in bio") score 0.17 forever on
            # literal queries. Lead with niche action footage instead —
            # the words are generic, the video must still be topical.
            specific = [f"{anchor} smartphone lifestyle",
                        f"{anchor} success"] + specific
        if core not in keyword.lower():
            specific.append(f"{keyword} {core}".strip())
        if parsed["geo"]:
            specific.append(f"{parsed['geo']} city")
        if aud_norm and aud_norm not in " ".join(specific).lower():
            specific.append(f"{aud_norm} working")
        for q in (extra_queries or []):
            if not q or q == keyword:
                continue
            qw = set(q.lower().split())
            if len(q.split()) >= 2 and (qw & (topic_words | kw_words)):
                specific.append(q)
            else:
                continue  # quarantined below
        low = keyword.lower()
        for word, syns in self.QUERY_SYNONYMS.items():
            if word in low:
                specific.append(low.replace(word, random.choice(syns), 1))
                break
        generic = []
        for q in (extra_queries or []):
            if q and q != keyword and q not in specific:
                generic.append(q)
        # B64: the one door every query passes on its way to a vendor. A
        # single word is not a shot, so it is rebuilt from the line's subject
        # or quarantined -- never searched. Already-shaped queries are left
        # exactly as they were: this repairs the blind asks, it does not
        # rewrite the query lane.
        from content_gen import shot_query as _shotq
        _repaired, _dropped = [], []

        def _shape(q):
            _c = _clean_query(q)
            if len(_c.split()) >= 2:
                return _c
            _s = _shotq(_c, line_text, core, anchor, visual_query,
                        avoid=self.ABSTRACT_WORDS)
            if _s:
                _repaired.append(f"{_c or '(empty)'} -> {_s}")
                return _s
            _dropped.append(_c or "(empty)")
            return ""

        specific = [_s for _s in (_shape(q) for q in specific) if _s]
        generic = [_s for _s in (_shape(q) for q in generic) if _s]
        if _repaired or _dropped:
            print(f"  Query shape: {len(_repaired)} one-word ask(s) rebuilt, "
                  f"{len(_dropped)} quarantined.")
            try:
                from safe_state import run_guard as _rgQ
                _rgQ("sourcing.query_shape",
                     lambda: {"ok": not _dropped,
                              "detail": ("rebuilt: " + "; ".join(_repaired[:3])
                                         + " | quarantined: "
                                         + ", ".join(_dropped[:3]))[:200]},
                     "record", default=True)
            except Exception:  # noqa: BLE001
                pass
        # dedupe, keep order
        specific = list(dict.fromkeys(specific))
        generic = list(dict.fromkeys(generic))
        # Query memory: same queries across videos return same-vibe pools
        # (proven: viewers sense repeats no ledger can catch — different
        # clip IDs, same look). Queries searched in the last 48h sink to
        # the back; fresh angles lead. Starvation-proof: order only.
        try:
            _recent = self._recent_queries()
            if _recent:
                _fresh = [q for q in specific if q.lower() not in _recent]
                _sunk = [q for q in specific if q.lower() in _recent]
                if _fresh:
                    specific = _fresh + _sunk
                    print(f"  Query memory: {len(_sunk)} recent "
                          f"querie(s) sunk.")
        except Exception:  # noqa: BLE001
            pass
        return specific, generic

    def search_nasa_videos(self, keyword: str, count: int = 8):
        """NASA Image+Video Library (images-api.nasa.gov): KEYLESS, public
        domain. Best for space/tech/motivation skies, weak for money/food.
        Returns normalized (videos, total). Never raises."""
        out = []
        try:
            import requests as _rq
            r = _rq.get("https://images-api.nasa.gov/search",
                        params={"q": keyword, "media_type": "video",
                                "page_size": min(count, 10)}, timeout=15)
            if r.status_code != 200:
                return [], 0
            items = (r.json().get("collection", {}) or {}).get("items", [])
            for it in items[:count]:
                try:
                    href = it.get("href", "")
                    data = (it.get("data") or [{}])[0]
                    links = it.get("links") or []
                    poster = links[0].get("href", "") if links else ""
                    if not href:
                        continue
                    m = _rq.get(href, timeout=15)
                    if m.status_code != 200:
                        continue
                    files = [u for u in m.json() if isinstance(u, str)
                             and u.lower().split("?")[0].endswith(".mp4")]
                    if not files:
                        continue
                    # smallest mp4: preview-grade renditions, not GB masters
                    files.sort(key=lambda u: ("1280" not in u and "720" not in u,
                                              len(u)))
                    vid = "nasa_" + str(abs(hash(
                        data.get("nasa_id", href))) % 10**10)
                    out.append({"id": vid, "image": poster, "poster": poster,
                                "query": keyword,
                                "video_files": [{"link": u} for u in files[:2]]})
                except Exception:  # noqa: BLE001
                    continue
            return out, len(out)
        except Exception:  # noqa: BLE001
            return [], 0

    def search_mixkit_videos(self, keyword: str, count: int = 8):
        """Mixkit free stock (mixkit.co): KEYLESS, free commercial license.
        No API — resolved from listing pages, so this is best-effort and
        may go quiet if they redesign. Returns normalized videos. Never
        raises."""
        out = []
        try:
            import re as _re
            import requests as _rq
            slug = _re.sub(r"[^a-z0-9]+", "-", keyword.lower()).strip("-")
            seen = set()
            for url in (f"https://mixkit.co/free-stock-video/{slug}/",
                        "https://mixkit.co/search/?q=" + _re.sub(
                            r"\s+", "+", keyword.strip())):
                try:
                    r = _rq.get(url, timeout=15,
                                headers={"User-Agent": "Mozilla/5.0"})
                    if r.status_code != 200:
                        continue
                    for m in _re.findall(
                            r"https://assets\.mixkit\.co/videos/[^\s\"']+?\.mp4",
                            r.text):
                        if m in seen:
                            continue
                        seen.add(m)
                        out.append({"id": "mixkit_" + str(abs(hash(m)) % 10**10),
                                    "image": "", "poster": "",
                                    "query": keyword,
                                    "video_files": [{"link": m}]})
                        if len(out) >= count:
                            return out, len(out)
                except Exception:  # noqa: BLE001
                    continue
            return out, len(out)
        except Exception:  # noqa: BLE001
            return [], 0

    def search_pixabay_videos(self, keyword: str, count: int = 15,
                                 orientation: str = "portrait",
                                 page: Optional[int] = None):
        """Pixabay provider. Returns normalized (videos, total). MANDATORY
        second pool (order): missing key aborts honestly unless
        JOJO_ALLOW_NO_PIXABAY=1 explicitly bypasses (receipted)."""
        if not self.pixabay_key:
            try:
                import os as _oP
                if (_oP.getenv("JOJO_ALLOW_NO_PIXABAY", "") or "").strip(
                        ).lower() in ("1", "true", "yes", "on"):
                    try:
                        from failreceipt import emit as _emitP
                        _emitP("footage", "pixabay bypassed by explicit flag",
                               "pexels+cache only", -1.0, keyword)
                    except Exception:  # noqa: BLE001
                        pass
                    return [], 0
            except Exception:  # noqa: BLE001
                pass
            raise RuntimeError(
                "Pixabay pool mandatory but PIXABAY_API_KEY missing "
                "(free key, 60s). Bypass explicitly with "
                "JOJO_ALLOW_NO_PIXABAY=1, never silently.")
        url = "https://pixabay.com/api/videos/"
        params = {"key": self.pixabay_key, "q": keyword,
                  "per_page": min(count, 200),
                  "orientation": "vertical" if orientation == "portrait" else "horizontal",
                  "page": page or random.randint(1, 10)}
        last_err = None
        for attempt in range(2):
            try:
                response = requests.get(url, params=params, timeout=15)
                response.raise_for_status()
                data = response.json()
                out = []
                for hit in data.get("hits", []):
                    files = []
                    for quality in ("large", "medium", "small"):
                        v = (hit.get("videos") or {}).get(quality) or {}
                        if v.get("url"):
                            files.append({"link": v["url"],
                                          "width": v.get("width", 0),
                                          "height": v.get("height", 0),
                                          "file_type": "video/mp4",
                                          "quality": "hd" if quality == "large" else "sd"})
                    if files:
                        out.append({"id": f"px{hit.get('id')}",
                                    "video_files": files,
                                    "source": "pixabay",
                                    "poster": hit.get("previewURL", "")})
                return out, data.get("totalHits", 0)
            except Exception as e:
                last_err = e
                time.sleep(2 * (attempt + 1))
        print(f"Pixabay search failed for '{keyword}': {last_err}")
        return [], 0

    def search_pexels_videos(self, keyword: str, count: int = 15,
                              orientation: str = "portrait",
                              page: Optional[int] = None):
        """Returns (videos, total_results). Random page unless specified."""
        # Circuit breaker: 2 rate-limits in one run means Pexels is throttling
        # us (yesterday's 274s sourcing death). Stop knocking — Pixabay +
        # cache carry the rest of the run instead of 30s sleeps per line.
        if getattr(self, "_pexels_cutoff", False):
            return [], 0
        # F5: no key, no knocking. A missing key 403s with certainty —
        # skip the 3x15s retry storm and fall straight to Pixabay+cache.
        if not (getattr(self, "api_key", "") or "").strip():
            print("   Pexels key missing: skipping Pexels (no retry storm), "
                  "Pixabay + cache carry on.")
            return [], 0
        url = "https://api.pexels.com/videos/search"
        params = {
            "query": keyword,
            "per_page": min(count, 80),
            "orientation": orientation,
            "page": page or random.randint(1, 50),
        }
        headers = {"Authorization": self.api_key}

        last_err = None
        for attempt in range(3):
            try:
                response = requests.get(url, headers=headers, params=params, timeout=15)
                response.raise_for_status()
                data = response.json()
                videos = data.get('videos', [])
                if not videos and params["page"] != 1:
                    # random deep page came back empty: retry deterministically
                    params["page"] = 1
                    response = requests.get(url, headers=headers, params=params, timeout=15)
                    response.raise_for_status()
                    data = response.json()
                    videos = data.get('videos', [])
                return videos, data.get('total_results', 0)
            except Exception as e:
                last_err = e
                # 429 = rate-limited after this morning's hammering. Hammering
                # back 3x fast makes it worse. Back off once (30s), then give
                # up the query so the ladder falls through to cache/Pixabay
                # instead of burning the 240s budget.
                status = getattr(getattr(e, "response", None), "status_code", 0)
                if status == 429 or "429" in str(e)[:60]:
                    self._pexels_429s = getattr(self, "_pexels_429s", 0) + 1
                    if self._pexels_429s >= 2:
                        self._pexels_cutoff = True
                        print("Pexels throttling repeatedly (429 x2): Pexels off "
                              "for this run, Pixabay + cache carry on.")
                        return [], 0
                    print(f"Pexels rate-limited (429) on '{keyword}': "
                          f"backing off 30s, then using fallback pools.")
                    time.sleep(30)
                    return [], 0
                # F7: same breaker for a SICK provider. Two consecutive
                # 503s mean Pexels is down, not unlucky — stop spending
                # 3x15s+backoff per keyword (~160s/video) and fall through
                # immediately, exactly like the 429 row above.
                if status == 503 or "503" in str(e)[:60]:
                    self._pexels_503s = getattr(self, "_pexels_503s", 0) + 1
                    if self._pexels_503s >= 2:
                        self._pexels_cutoff = True
                        print("Pexels sick repeatedly (503 x2): Pexels off "
                              "for this run, Pixabay + cache carry on.")
                        return [], 0
                time.sleep(2 * (attempt + 1))
        print(f"Pexels video search failed for '{keyword}' after 3 tries: {last_err}")
        try:
            from failreceipt import recovered as _recP
            if _recP("pexels", f"3 tries failed for '{keyword[:40]}'"):
                print("   Pexels: 3rd strike today — HOLDING this pool, "
                      "Pixabay + cache carry the run.")
                try:
                    self._pexels_cutoff = True
                except Exception:  # noqa: BLE001
                    pass
        except Exception:  # noqa: BLE001
            pass
        return [], 0
    
    def pick_best_file(self, video: Dict) -> Optional[str]:
        """Prefer vertical HD (1080x1920-ish), avoid heavy 4K masters."""
        files = [f for f in video.get('video_files', [])
                 if f.get('link', '').endswith('.mp4') or f.get('file_type') == 'video/mp4']
        if not files:
            files = video.get('video_files', [])
        if not files:
            return ""
        def score(f):
            w, h = f.get('width', 0), f.get('height', 0)
            s = 0
            if h >= w and h > 0:
                s += 2000  # portrait bonus for 9:16 output
            s -= abs(h - 1920) * 1.0 + abs(w - 1080) * 2.0
            if w >= 720 and h >= 1280:
                s += 1000  # meets minimum quality
            if w > 2000 or h > 2560:
                s -= 5000  # 4K penalty: huge downloads, slow renders
            if f.get('quality') == 'hd':
                s += 500
            return s
        best = max(files, key=score)
        return best.get('link', '')

    def _frame_stats(self, path: str) -> tuple:
        """(mean, p10) luma across 3 frames (25/50/75%) via PIL thumbnails.
        (99.0, 99.0) = unreadable, always passes. Never raises."""
        try:
            import tempfile as _tf
            import os as _os
            from proc import run as _run2
            from PIL import Image as _PI
            try:
                _pr = _run2(["ffprobe", "-v", "error", "-show_entries",
                             "format=duration", "-of",
                             "default=noprint_wrappers=1:nokey=1", path],
                            timeout=15)
                _dur = max(2.0, float((_pr.stdout or "8").strip().split()[0]))
            except Exception:  # noqa: BLE001
                _dur = 8.0
            _vals = []
            for _frac in (0.25, 0.5, 0.75):
                _tmp = _tf.mktemp(suffix=".png")
                try:
                    _run2(["ffmpeg", "-y", "-ss", f"{_frac * _dur:.2f}",
                           "-i", path, "-vframes", "1", "-s", "160x160",
                           _tmp], timeout=30)
                    if _os.path.exists(_tmp):
                        _px = list(_PI.open(_tmp).convert("L").getdata())
                        if _px:
                            _vals.append(sum(_px) / len(_px))
                except Exception:  # noqa: BLE001
                    pass
                finally:
                    try:
                        _os.remove(_tmp)
                    except Exception:  # noqa: BLE001
                        pass
            if not _vals:
                return (99.0, 99.0)
            _vals.sort()
            return (sum(_vals) / len(_vals), _vals[0])
        except Exception:  # noqa: BLE001
            return (99.0, 99.0)

    def _mean_brightness(self, path: str) -> float:
        """Kept for compat. Never raises."""
        try:
            return self._frame_stats(path)[0]
        except Exception:  # noqa: BLE001
            return 99.0

    def download_video(self, video: Dict, save_path: str) -> bool:
        video_url = self.pick_best_file(video)
        if not video_url:
            return False
        for attempt in range(3):
            try:
                response = requests.get(video_url, timeout=(15, 90), stream=True)
                response.raise_for_status()

                with open(save_path, 'wb') as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        f.write(chunk)

                if os.path.getsize(save_path) < 50000:
                    raise RuntimeError("file too small, likely an error page")
                # sanity: must be a prob-able video
                if not self._verify_video(save_path):
                    raise RuntimeError("ffprobe rejected file")
                return True
            except Exception as e:
                if attempt == 2:
                    print(f"Video download failed for {save_path}: {e}")
                time.sleep(2 * (attempt + 1))
                if os.path.exists(save_path):
                    try:
                        os.remove(save_path)
                    except Exception:
                        pass
        return False

    @staticmethod
    def _verify_video(path: str) -> bool:
        from proc import run as _run
        try:
            r = _run(["ffprobe", "-v", "error", "-show_entries",
                      "stream=codec_type", "-of", "csv", path],
                     timeout=20)
            return "video" in r.stdout
        except Exception:
            return False
    
    def report_clips(self, video_ids) -> int:
        """Permanently ban wrong clips (e.g. wrong country/subject).

        Pass Pexels IDs from the run log filenames (the number after the
        keyword: business_growth_12345678.mp4 -> 12345678). They are also
        removed from disk immediately.
        """
        if isinstance(video_ids, int):
            video_ids = [video_ids]
        blocked = self.cache.setdefault("blocked_ids", [])
        n = 0
        for vid in video_ids:
            if str(vid) not in blocked:
                blocked.append(str(vid))
                n += 1
        self._save_cache()
        gone = 0
        for f in os.listdir(self.assets_folder):
            if f.endswith(".mp4") and any(f.endswith(f"_{v}.mp4") for v in video_ids):
                try:
                    os.remove(os.path.join(self.assets_folder, f))
                    gone += 1
                except Exception:  # noqa: BLE001
                    pass
        print(f"  Blocked {n} clip(s), deleted {gone} file(s). They will never return.")
        return n

    def _is_blocked(self, video_id) -> bool:
        return str(video_id) in self.cache.get("blocked_ids", [])

    def _mark_used(self, video_id: int, query: str):
        used = self.cache.setdefault("used_ids", {})
        used[str(video_id)] = {"query": query, "timestamp": time.time()}
        while len(used) > self.MAX_USED_IDS:  # bound file size, drop oldest
            used.pop(next(iter(used)))
        self._save_cache()

    def _is_used(self, video_id: int) -> bool:
        return str(video_id) in self.cache.get("used_ids", {})

    def _query_memory_file(self) -> str:
        from pathlib import Path as _P
        return str(_P(__file__).resolve().parent / "output" / ".query_memory.json")

    def _record_queries(self, queries) -> None:
        """Remember searched queries ({query: epoch}, capped + pruned).
        Powers rotation below. Never raises."""
        try:
            import time as _t
            p = self._query_memory_file()
            mem = {}
            if os.path.exists(p):
                try:
                    mem = json.load(open(p, encoding="utf-8"))
                    mem = mem if isinstance(mem, dict) else {}
                except Exception:  # noqa: BLE001
                    mem = {}
            now = _t.time()
            for q in (queries or []):
                if q:
                    mem[str(q).lower()] = now
            # prune: older than 14 days, then oldest beyond 500
            mem = {q: t for q, t in mem.items() if now - t < 14 * 86400}
            if len(mem) > 500:
                mem = dict(sorted(mem.items(), key=lambda kv: kv[1])[-500:])
            with open(p, "w", encoding="utf-8") as f:
                json.dump(mem, f)
        except Exception:  # noqa: BLE001
            pass

    def _recent_queries(self, hours: int = 48) -> set:
        """Queries searched in the last N hours. Never raises."""
        try:
            import time as _t
            p = self._query_memory_file()
            if not os.path.exists(p):
                return set()
            mem = json.load(open(p, encoding="utf-8"))
            if not isinstance(mem, dict):
                return set()
            now = _t.time()
            return {q for q, t in mem.items() if now - t < hours * 3600}
        except Exception:  # noqa: BLE001
            return set()

    def fetch_fresh_pool(self, queries: List[str], per_query: int = 15,
                         orientation: str = "portrait"):
        """One API hit per query per provider, random pages; merged, deduped,
        unused-first. Returns (video, query) pairs for traceability."""
        _qclean, _qseen = [], set()
        for _q in (queries or []):
            _c = _clean_query(_q)
            if _c and _c not in _qseen:
                _qseen.add(_c)
                _qclean.append(_c)
        # B64 net: build_queries shapes every ask, but this is the door the
        # vendor is actually called from, and other callers reach it too. A
        # one-word ask is dropped while any shaped ask survives; if it is all
        # we have, it stands -- an unsearched line aborts the whole video,
        # which costs a click, and a weak pool is still ranked by CLIP.
        _wide = [_q for _q in _qclean if len(_q.split()) >= 2]
        _thin = [_q for _q in _qclean if len(_q.split()) < 2]
        if _thin:
            try:
                from safe_state import run_guard as _rgT
                _rgT("sourcing.vendor_query_shape",
                     lambda: {"ok": False,
                              "detail": (f"{len(_thin)} one-word ask(s) "
                                         f"{['kept: no shaped ask', 'dropped'][bool(_wide)]}: "
                                         + ", ".join(_thin[:4]))[:200]},
                     "record", default=True)
            except Exception:  # noqa: BLE001
                pass
            if _wide:
                print(f"  Vendor door: {len(_thin)} one-word ask(s) dropped, "
                      f"{len(_wide)} shaped ask(s) searched.")
        queries = _wide or _qclean
        self._record_queries(queries)
        pool, seen = [], set()

        def _add(videos, query):
            for v in videos:
                vid = v.get("id")
                if vid and vid not in seen and not self._is_blocked(vid):
                    seen.add(vid)
                    pool.append((v, query))

        # Phase 1: Pexels for ALL queries in parallel (sourcing is 50%+
        # of render time and every query waited its turn — proven 99s of
        # 190s on wire idle). 4 workers max: harder bursts trip 429s and
        # the existing cutoff already handles that honestly.
        _pres = {}
        try:
            with ThreadPoolExecutor(
                    max_workers=min(4, len(queries) or 1)) as _ex:
                _futs = {_ex.submit(self.search_pexels_videos, q,
                                    per_query, orientation): q
                         for q in queries}
                for _fut in as_completed(_futs):
                    try:
                        _pres[_futs[_fut]] = _fut.result()
                    except Exception:  # noqa: BLE001
                        _pres[_futs[_fut]] = ([], 0)
        except Exception:  # noqa: BLE001
            _pres = {}
        for q in queries:
            _pv = _pres.get(q)
            if _pv is None:
                _pv = self.search_pexels_videos(q, count=per_query,
                                                orientation=orientation)
            videos, total = _pv
            _add(videos, q)
            # Pixabay second, and only while the pool is still thin: halves
            # API time whenever Pexels already delivers.
            if self.pixabay_key and len(pool) < per_query * 2:
                videos2, _ = self.search_pixabay_videos(q, count=8,
                                                         orientation=orientation)
                _add(videos2, q + " [pixabay]")
            # Keyless pools (NASA, Mixkit) fill thin queries for free.
            # Each is best-effort and silent on failure — the ladder below
            # never depends on them.
            if len(pool) < per_query:
                try:
                    _nv, _ = self.search_nasa_videos(q, count=6)
                    _add(_nv, q + " [nasa]")
                except Exception:  # noqa: BLE001
                    pass
            if len(pool) < per_query:
                try:
                    _mv, _ = self.search_mixkit_videos(q, count=6)
                    _add(_mv, q + " [mixkit]")
                except Exception:  # noqa: BLE001
                    pass
            time.sleep(0.1)
        fresh = [(v, q) for v, q in pool if not self._is_used(v.get("id"))]
        if fresh:
            return fresh
        if pool:  # entire known pool consumed -> recycle with notice, keep variety via shuffle
            print(f"  Pool recycled ({len(self.cache.get('used_ids', {}))} clips used to date).")
            for v, q in pool:
                self.cache.get("used_ids", {}).pop(str(v.get("id")), None)
            self._save_cache()
            random.shuffle(pool)
            return pool
        return []

    def _fetch_yt_refs(self, topic: str, max_n: int = 5) -> List[str]:
        """Reference look of the REAL thing: top YouTube thumbnails for the
        topic (official API, thumbnails only — no video downloads, no ToS
        games). Movies niche only: grounds QA in the film's actual palette,
        costumes and sets instead of keyword guesses. One 100-unit search
        per video, cached 30 days by topic. [] on any failure (text-only
        fallback). Never raises."""
        import hashlib as _hl
        import time as _tm
        refs_dir = os.path.join(self.assets_folder, ".refs",
                                _hl.md5(topic.lower().encode()).hexdigest()[:12])
        try:
            if os.path.isdir(refs_dir):
                have = sorted(f for f in os.listdir(refs_dir)
                              if f.endswith(".jpg"))
                fresh = [os.path.join(refs_dir, f) for f in have
                         if _tm.time() - os.path.getmtime(
                             os.path.join(refs_dir, f)) < 30 * 86400]
                if len(fresh) >= 3:
                    return fresh[:max_n]
            os.makedirs(refs_dir, exist_ok=True)
            from upload_engine import get_authenticated_service
            youtube = get_authenticated_service()
            res = youtube.search().list(
                q=f"{topic} movie", type="video", videoDuration="short",
                order="relevance", maxResults=max_n, part="snippet").execute()
            out = []
            for item in (res.get("items", []) or [])[:max_n]:
                try:
                    thumbs = (((item.get("snippet", {}) or {})
                               .get("thumbnails", {})) or {})
                    url = ((thumbs.get("medium") or {}) .get("url")
                           or (thumbs.get("default") or {}).get("url", ""))
                    if not url:
                        continue
                    dest = os.path.join(refs_dir, f"ref_{len(out)}.jpg")
                    if self._fetch_poster(url, dest):
                        out.append(dest)
                except Exception:  # noqa: BLE001
                    continue
            print(f"  YT references: {len(out)} look-targets for '{topic[:40]}'.")
            return out
        except Exception as e:  # noqa: BLE001
            print(f"  YT references skipped ({str(e)[:100]}). Text-only QA.")
            return []

    def _rank_visually(self, picks, line_text: str, refs=(), niche: str = "",
                       floor: float = 0.15):
        """Order pool by CLIP similarity to the spoken line, best first.

        floor: pre-download bar — candidates scoring below it NEVER download
        (bandwidth + render retries cost more than the extra choice is worth).
        Returns (ranked_picks, best_score), and each pick carries its own
        "match" score so the cut plan can say how well the picture answered
        the words. Returns (picks, 0.0) when the model is unavailable, and
        files that abstain as a RECORD row: unmeasured is not matched.

        B62: this used to shuffle its own top half before returning it, and
        the caller then drew at random from that half again. Two dice over
        one measurement: with 14 ranked candidates and 2 picks, the best
        clip aired about 2 times in 7. Variety is already bought upstream —
        fetch_fresh_pool drops every used id and only recycles, shuffled,
        when the whole pool is spent — so the ranking is now the choice.
        """
        try:
            from visual_matcher import available, score_images
            if not available():
                return picks, 0.0
            tmpdir = os.path.join(self.assets_folder, ".posters")
            os.makedirs(tmpdir, exist_ok=True)
            poster_of, paths = {}, []
            with ThreadPoolExecutor(max_workers=6) as ex:
                futs = {}
                for video, query in picks:
                    url = video.get("image") or video.get("poster", "")
                    if not url:
                        continue
                    dest = os.path.join(tmpdir, f"{video.get('id', 'x')}.jpg")
                    if os.path.exists(dest) and os.path.getsize(dest) > 3000:
                        poster_of[id(video)] = dest
                        paths.append(dest)
                    else:
                        futs[ex.submit(self._fetch_poster, url, dest)] = (video, dest)
                for fut in as_completed(futs):
                    video, dest = futs[fut]
                    if fut.result():
                        poster_of[id(video)] = dest
                        paths.append(dest)
            if not paths:
                return picks, 0.0
            scores = score_images(line_text, paths)
            if not scores:
                return picks, 0.0
            # Negative veto: fantasy/costume content that slips through
            # keyword search (proven: superhero pushing a shopping cart
            # shipped in a money video). Any poster scoring HIGHER on
            # fantasy than on the spoken line is vetoed outright — it can
            # never win, no matter the pool size. Scored on the top 8
            # contenders only (speed: the second CLIP pass costs ~half).
            # SKIPPED for movies/stories: fantasy IS the genre there
            # (a dragon poster in a myths video is correct, not trash).
            try:
                if (niche or "").lower() in ("movies", "stories"):
                    _neg, _top8, _veto_paths = {}, [], set()
                else:
                    from visual_matcher import score_images as _score2
                    _top8 = sorted(paths,
                                   key=lambda _p: -scores.get(_p, 0.0))[:8]
                    _neg = _score2("superhero cartoon costume alien monster "
                                   "fantasy warrior clown animation drawing "
                                   "illustration anime", _top8)
                    _veto_paths = set()
                    for _p in list(paths):
                        # Fantasy within 0.05 of topical = suspect (proven
                        # guilty pair: 0.218 fantasy vs 0.238 topical).
                        if _neg.get(_p, 0.0) + 0.05 >= scores.get(_p, 0.0):
                            scores[_p] = 0.0
                            _veto_paths.add(_p)
                    if _veto_paths:
                        print(f"  Fantasy veto: {len(_veto_paths)} costume "
                              f"clip(s) killed.")
                    # Exclusion, not deprioritizing: the sampler below draws
                    # from the whole pool, so sunk scores would still ship.
                    # Poster-less clips (Mixkit) are never vetoed — no poster,
                    # no judgment. Last-resort guard: never empty the pool.
                    _kept = [(v, q) for v, q in picks
                             if poster_of.get(id(v), "") not in _veto_paths]
                    if _kept:
                        picks = _kept
            except Exception:  # noqa: BLE001
                pass
            # Daylight gate: night-mud posters score fine on words but ship
            # black video (proven: a shipped ending at 75% black). Dark
            # posters (mean < 30) sink to the sampling bottom — never banned,
            # just last resort. Pitch-black (< 20) in non-dark niches is a
            # VETO: it always renders mud, and downloading it first to find
            # out wastes the whole retry loop (Cut-6 class waste).
            try:
                from PIL import Image as _PI
                _dark_n, _veto_n = 0, 0
                _strict_dl = (niche or "").lower() not in ("movies", "stories")
                for _p in paths:
                    try:
                        _im = _PI.open(_p).convert("L").resize((80, 80))
                        _px = list(_im.getdata())
                        _mean = sum(_px) / len(_px)
                        if _strict_dl and _mean < 20:
                            scores[_p] = 0.0
                            _veto_n += 1
                        elif _mean < 30:
                            scores[_p] = round(scores.get(_p, 0.0) * 0.3, 3)
                            _dark_n += 1
                    except Exception:  # noqa: BLE001
                        continue
                if _dark_n:
                    print(f"  Daylight gate: {_dark_n} night poster(s) sunk.")
                if _veto_n:
                    print(f"  Daylight veto: {_veto_n} pitch-black poster(s) killed.")
            except Exception:  # noqa: BLE001
                pass
            # Reference blend (movies): candidates that LOOK like the real
            # film (via YT thumbnail targets) outrank keyword guesses.
            # 60% words + 40% look. No refs -> pure text scores, unchanged.
            if refs:
                try:
                    from visual_matcher import reference_scores
                    look = reference_scores(paths, list(refs))
                    if look:
                        scores = {p: round(0.6 * s + 0.4 * look.get(p, 0.0), 3)
                                  for p, s in scores.items()}
                except Exception:  # noqa: BLE001
                    pass
            ranked = sorted(picks,
                            key=lambda VQ: -scores.get(
                                poster_of.get(id(VQ[0]), ""), 0.0))
            best = scores.get(poster_of.get(id(ranked[0][0]), ""), 0.0)
            print(f"  Visual match: best {best:.2f} "
                  f"({'above p90 of unrelated' if best >= CLIP_UNRELATED_P90
                     else 'at the median of correct footage' if best >= CLIP_CORRECT_MEDIAN
                     else 'inside the overlap - cosine cannot tell'}).")
            # Pre-download floor: sub-floor candidates never cost bandwidth.
            # Last-resort guard keeps the pool alive when EVERYTHING is weak
            # (a thin best-0.16 still beats aborting the video).
            _above = [(v, q) for v, q in ranked
                      if scores.get(poster_of.get(id(v), ""), 0.0) >= floor]
            if _above:
                _dropped = len(ranked) - len(_above)
                if _dropped:
                    print(f"  Pre-download floor ({floor:.2f}): "
                          f"{_dropped} weak candidate(s) skipped before download.")
                ranked = _above
                best = scores.get(poster_of.get(id(ranked[0][0]), ""), 0.0)
            # B62: the score rides with the clip, so the cut plan and the
            # match ledger can say HOW well the picture answered the words.
            for _v, _q in ranked:
                try:
                    _v["match"] = round(float(scores.get(
                        poster_of.get(id(_v), ""), 0.0)), 3)
                except Exception:  # noqa: BLE001
                    pass
            return ranked, best
        except Exception as e:  # noqa: BLE001
            print(f"  Visual ranking skipped ({e}).")
            try:
                from safe_state import guard_unknown as _guR
                _guR("sourcing.clip_rank", "record",
                     f"{type(e).__name__}: {e}"[:160], default=True)
            except Exception:  # noqa: BLE001
                pass
            return picks, 0.0

    def _fetch_poster(self, url: str, dest: str) -> bool:
        import requests as _rq
        try:
            r = _rq.get(url, timeout=20)
            r.raise_for_status()
            with open(dest, "wb") as f:
                f.write(r.content)
            return os.path.getsize(dest) > 3000
        except Exception:  # noqa: BLE001
            return False

    def download_videos(self, keyword: str, count: int = 3,
                        extra_queries: Optional[List[str]] = None,
                        orientation: str = "portrait",
                        topic: str = "", niche: str = "",
                        line_text: str = "", visual: bool = True,
                        deadline: float = 0.0,
                        section: str = "",
                        visual_query: str = "",
                        refs=()) -> List[str]:
        # Graceful downgrade: past the deadline the line ships poster-ranked
        # only (no CLIP video rerank). A slightly weaker match beats a
        # whole aborted video — proven by the 09-14 342s sourcing abort.
        # The POST-download footage check is exempt: it is the only thing that
        # ever sees what actually arrived, and the deadline used to switch it
        # off for 6 of 8 lines (proven render 10: a lettuce bin aired over
        # "scan the aisle for solid frames" and nothing was allowed to object).
        _deep = True
        if deadline and time.time() > deadline and visual:
            print(f"  Budget guard: past sourcing deadline, fast path for '{keyword}'.")
            visual = False
        specific, generic = self.build_queries(keyword, extra_queries, topic,
                                               niche, section,
                                               visual_query=visual_query,
                                               line_text=line_text)
        # CLIP judges the picture against the SHOT, not the caption. "scan the
        # aisle" scores 0.24 on a lettuce bin because the sentence itself is
        # ambiguous; "used sofa frame upholstery" is not.
        _judge = _judge_phrase(visual_query, keyword, line_text)
        # Anchor the shot to the subject. Render 11 proved why: the line
        # "sand each leg" produced the shot phrase "dusty sanding wood", and
        # a beach clip scored 0.24 against it because CLIP reads "dusty sand"
        # as sand. Three of 39.8 seconds aired ocean. Appending the topic's
        # core noun turns the judge into "dusty sanding wood furniture", which
        # a beach cannot answer.
        try:
            from content_gen import parse_topic as _pt_anchor
            _core_a = str(_pt_anchor(topic or "")["core"]).strip()
            if _core_a and _core_a.lower() not in _judge.lower():
                _judge = f"{_judge} {_core_a}"
        except Exception:  # noqa: BLE001
            pass
        # The hook buys a higher bar than the rest of the video. This channel's
        # retention curve reports a 0-30s hold, so the first sentence is where
        # the swipe happens -- yet the floor under it was the same 0.15 as
        # under a throwaway CTA. Render 12 showed the cost: the hook's pool
        # came back "weak - thin pool" at 0.21 and a motion-blurred child
        # crawling on a floor aired under "I turned a $12 thrift chair into a
        # sell-ready piece". Starvation-safe: if nothing clears the bar the
        # ranked pool still stands, the line just gets told out loud.
        # 0.22 was still inside the measured unrelated band (p88), so the hook
        # bar moves to the strong line and the body to the air bar.
        # REVERSED the same day, by the measurement in the constants block: an
        # absolute floor above ~0.16 deletes correct footage seven times faster
        # than it deletes wrong footage (bar 0.25 kills 75% of the clips that
        # were right for their own sentence). The hook keeps a real safeguard --
        # it is ranked hardest and printed loudest -- but the floor here is the
        # void bar, not a taste bar.
        _floor = CLIP_VOID_BAR
        # Retry ladder: full queries -> progressively shorter keyword ->
        # generic pools. Repeats are NEVER used as filler; an empty line
        # aborts the run loudly instead.
        attempts = [specific]
        words = (visual_query or keyword).split()
        for n in range(len(words) - 1, 1, -1):
            short = " ".join(words[:n])
            if short not in specific:
                attempts.append([short])
        attempts.append(generic)
        picks, generic_used = [], 0
        for pool_queries in attempts:
            if len(picks) >= count:
                break
            if not pool_queries:
                continue
            pool = self.fetch_fresh_pool(pool_queries, orientation=orientation)
            if not pool:
                continue
            need = count - len(picks)
            # Rank the pool BEFORE choosing. It used to be: draw `need`
            # candidates at random, download them, and only then let CLIP
            # judge the handful that luck selected -- so the best clip in
            # the search results was usually never even looked at, and a
            # cactus could win a furniture line on a coin flip. Posters are
            # small and cached by id; the videos are not.
            _cand = pool
            if len(pool) > 14:
                _cand = pool[:14]
            try:
                _cand, _bestC = self._rank_visually(_cand, _judge,
                                                    floor=_floor,
                                                    refs=refs, niche=niche)
                if not _bestC:
                    from safe_state import guard_unknown as _guC
                    _guC("sourcing.clip_rank", "record",
                         "no score: model unavailable or no posters",
                         default=True)
            except Exception as _eC:  # noqa: BLE001
                _cand = pool
                try:
                    from safe_state import guard_unknown as _guC2
                    _guC2("sourcing.clip_rank", "record",
                          f"{type(_eC).__name__}: {_eC}"[:160], default=True)
                except Exception:  # noqa: BLE001
                    pass
            # B62: best first, not a draw from the top half. The old line drew
            # `need` clips at random from the leading half of the ranked pool,
            # which let a cactus win a furniture line on a coin flip AFTER
            # CLIP had already said which clip was the furniture.
            take = _cand[:need]
            if pool_queries is not attempts[0]:
                generic_used += len(take)
            picks += take
        if generic_used:
            print(f"  Note: {generic_used}/{count} clip(s) from generic queries "
                  f"(topic pool was thin).")
        if not picks:
            # API down: only same-line cached clips may stand in, otherwise
            # the line stays empty and the run aborts honestly.
            prefix = keyword.replace(" ", "_") + "_"
            existing = [os.path.join(self.assets_folder, f)
                        for f in os.listdir(self.assets_folder)
                        if f.startswith(prefix) and f.endswith(".mp4")]
            if existing:
                print(f"  API unreachable, reusing {len(existing)} same-line files.")
                # F9: this cache path bypassed the repeat ban entirely
                # (proven: 3 shipped clips re-aired via pool reuse). Same
                # law applies: shipped footage never airs twice, whatever
                # door it enters through. Empty survivors fall through to
                # AI-drawn / honest abort below.
                kept, banned = self._ban_repeats(existing, topic or keyword)
                if kept:
                    # Same law as the live pool: the best-measured clip wins.
                    # Unmeasured files sort last, never first.
                    kept.sort(key=lambda _p: -clip_match_of(_p))
                    return kept[:min(count, len(kept))]
                print(f"  Cached files all aired before — falling through "
                      f"to AI/empty instead of repeating.")
            # Last resort: AI-drawn stills (never a blank line when the net
            # dies mid-run). Slow, capped, cached — aborts stay for truly
            # empty cases only.
            try:
                from ai_visuals import get_ai_clips
                ai = get_ai_clips(keyword, count, niche)
                if ai:
                    print(f"  AI-drawn fallback: {len(ai)} clip(s) for '{keyword}'.")
                    for p in ai:
                        self.clip_meta[p] = {"id": f"ai_{os.path.basename(p)}",
                                             "query": keyword + " (ai-drawn)",
                                             "poster": "", "line": keyword}
                    return ai
            except Exception:  # noqa: BLE001
                pass
            # Truly last resort, and it costs nothing: a card painted on this
            # machine (#36). Everything above this line needs a network --
            # Pexels a key, NASA and Mixkit a connection, Pollinations a
            # connection -- so on a struck free tier or an offline buyer the
            # line stayed empty and video_engine aborted the render on
            # "No UNAIRED clips for line N". A line with a card on it is a
            # video; a line with nothing on it is a failed run.
            try:
                from ai_visuals import get_local_clips
                cards = get_local_clips(keyword, line_text=line_text,
                                        topic=topic, niche=niche,
                                        count=max(1, min(count, 2)))
                if cards:
                    print(f"  Local card fallback: {len(cards)} clip(s) "
                          f"for '{keyword}' (no key, no network).")
                    for p in cards:
                        self.clip_meta[p] = {
                            "id": f"card_{os.path.basename(p)}",
                            "query": keyword + " (local card)",
                            "poster": "", "line": keyword}
                    return cards
            except Exception:  # noqa: BLE001
                pass
            print(f"  No video results for: {keyword}")
            return []

        # Visual-semantic ranking: CLIP scores each candidate's poster against
        # the SPOKEN LINE, so tomatoes get tomatoes. Winners download first;
        # losers never cost bandwidth. Graceful no-op without torch.
        # visual=False skips it (fast mode).
        best = 0.0
        if visual:
            picks, best = self._rank_visually(picks, _judge,
                                              floor=_floor,
                                              refs=refs, niche=niche)
            if best and best < 0.15:
                # Reject round: ONE small fresh fetch, capped. Bad matches
                # never ship silently — but a refetch storm (46 downloads)
                # must never blow the 240s budget or Pexels rate limits again.
                print(f"  Visual reject ({best:.2f}): refetching fresh candidates.")
                retry = self.fetch_fresh_pool(specific, per_query=5,
                                              orientation=orientation)
                have = {v.get("id") for v, _ in picks}
                retry = [(v, q) for v, q in retry if v.get("id") not in have]
                if retry:
                    need = max(count * 2, 4)
                    retry = random.sample(retry, min(need, len(retry)))
                    picks, best2 = self._rank_visually(picks + retry,
                                                       _judge,
                                                       refs=refs,
                                                       niche=niche)
                    print(f"  Visual re-match: best {best2:.2f}.")

        # Dedupe by clip id (pools from different attempts can overlap) and
        # claim picks immediately so nothing repeats within this run.
        # HARD CAP: never download more than count*2 per line. Uncapped
        # refetch pools once downloaded 46 clips for a count=2 line,
        # tripping Pexels 429s and the 240s budget abort.
        # Duration extremes (free metadata, zero bytes moved): sub-1.5s clips
        # loop visibly, 120s+ monsters download forever — both drop BEFORE
        # any download. Weak pools (best < 0.20) download count, not count*2:
        # scattering downloads across a bad pool is exactly the waste the
        # render retries then repeat.
        _cap = count if (visual and best and best < 0.20) else count * 2
        if visual and best and best < 0.20:
            print(f"  Thin pool (best {best:.2f}): downloading best-only "
                  f"({count}), not scattering.")
        seen, unique = set(), []
        for video, query in picks:
            vid = video.get("id", "x")
            if vid in seen:
                continue
            try:
                _dur = float(video.get("duration", 0) or 0)
            except Exception:  # noqa: BLE001
                _dur = 0.0
            if _dur and (_dur < 1.5 or _dur > 120):
                continue  # extreme length: loop-trash or download hog
            seen.add(vid)
            unique.append((video, query))
            self._mark_used(video.get("id", 0), keyword)
            if len(unique) >= _cap:
                break
        picks = unique

        # Pre-download repeat filter: pool top results are the same IDs
        # every run serves (proven 10/10: 5 aired clips re-downloaded,
        # then convicted post-merge while the backstop saw them too
        # late). Drop aired IDs BEFORE bandwidth burns; the backstop
        # ban below stays as second teeth. Empty survivors abort
        # honestly downstream instead of repeating.
        try:
            _sh_ids = set()
            try:
                _hh = self._load_history() or {}
            except Exception:  # noqa: BLE001
                _hh = {}
            for _k, _v in _hh.items():
                try:
                    if isinstance(_v, dict) and _v.get("shipped"):
                        _b = os.path.basename(_k)
                        _sh_ids.add(_b.rsplit("_", 1)[-1].rsplit(".", 1)[0])
                        _sh_ids.add(_b)
                except Exception:  # noqa: BLE001
                    continue
            if _sh_ids:
                _pre, _dropped = [], 0
                for _video, _query in picks:
                    try:
                        _vid = str((_video or {}).get("id", "x"))
                    except Exception:  # noqa: BLE001
                        _vid = "x"
                    if _vid in _sh_ids:
                        _dropped += 1
                        continue
                    _pre.append((_video, _query))
                if _dropped:
                    print(f"  Aired-ID prefilter: dropped {_dropped} "
                          f"already-shown clip(s) before download.")
                picks = _pre
        except Exception:  # noqa: BLE001
            pass

        downloaded = []
        with ThreadPoolExecutor(max_workers=8) as executor:
            futures = {}
            for video, query in picks:
                vid = video.get("id", "x")
                filename = f"{keyword.replace(' ', '_')}_{vid}.mp4"
                path = os.path.join(self.assets_folder, filename)
                self.clip_meta[path] = {
                    "id": vid, "query": query,
                    "poster": video.get("image") or video.get("poster", ""),
                    "line": keyword,
                    "photographer": (video.get("user") or {}).get("name", "")
                    if isinstance(video.get("user"), dict)
                    else str(video.get("user", ""))[:80],
                    "author_url": (video.get("user") or {}).get("url", "")
                    if isinstance(video.get("user"), dict) else "",
                    "source": "pixabay" if "[pixabay]" in str(query)
                    else ("nasa" if "[nasa]" in str(query)
                          else ("mixkit" if "[mixkit]" in str(query)
                                else "pexels")),
                    "license": "stock-commercial (provider terms)",
                }
                if (os.path.exists(path) and os.path.getsize(path) > 50000
                        and self._verify_video(path)):
                    downloaded.append(path)  # same clip, no re-download
                    self._mark_used(video.get("id", 0), keyword)
                else:
                    futures[executor.submit(self.download_video, video, path)] = (path, video)

            for future in as_completed(futures):
                path, video = futures[future]
                if future.result():
                    downloaded.append(path)
                    self._mark_used(video.get("id", 0), keyword)

        # Brightness screen: posters lie (bright button graphic, black
        # video). Drop mud BEFORE claiming — an empty pick aborts loudly
        # downstream instead of shipping a black line. Proven: CTA
        # 'call_to_action_button' clips at 83% black shipped, then a
        # mean-only floor still passed 57%-black segments. Rule: mean < 28
        # OR bottom-decile < 25 (half the frames near-black = mud).
        # Relaxed for movies/stories (dark is the genre): p10 < 8.
        # (niche or "") is in scope from the method signature.
        try:
            from concurrent.futures import ThreadPoolExecutor as _TPE2
            with _TPE2(max_workers=4) as _ex2:
                _bm = dict(zip(downloaded, _ex2.map(
                    self._frame_stats, downloaded)))
            _strict = (niche or "").lower() not in ("movies", "stories")
            _mud = [p for p in downloaded
                    if _bm.get(p, (99.0, 99.0))[0] < 28.0
                    or (_strict and _bm.get(p, (99.0, 99.0))[1] < 25.0)
                    or (not _strict and _bm.get(p, (99.0, 99.0))[1] < 8.0)]
            for _mp in _mud:
                print(f"  Brightness screen: dropped mud "
                      f"({os.path.basename(_mp)}).")
            downloaded = [p for p in downloaded if p not in _mud]
        except Exception:  # noqa: BLE001
            pass

        print(f"  Fresh clips: {keyword} ({len(downloaded)}/{count}, "
              f"{len(self.cache.get('used_ids', {}))} used lifetime)")
        if _deep and downloaded and _judge:
            downloaded = self._rerank_downloaded(downloaded, _judge,
                                                 refs=refs, tag=section)
        # Cross-video repeat ban: drop anything an earlier video showed
        # (exact file OR same pixels). Starved lines get ONE fresh-pages
        # refetch; a line left with zero aborts honestly downstream rather
        # than repeating. Ledger records only shipped clips.
        if downloaded:
            kept, banned = self._ban_repeats(downloaded, topic or keyword)
            if banned and len(kept) < count:
                pool = self.fetch_fresh_pool([keyword], orientation=orientation)
                have = {os.path.basename(p) for p in kept}
                fresh = 0
                for video, query in pool:
                    if fresh >= count - len(kept):
                        break
                    vid = video.get("id", "x")
                    filename = f"{keyword.replace(' ', '_')}_{vid}.mp4"
                    path = os.path.join(self.assets_folder, filename)
                    self.clip_meta[path] = {
                        "id": vid, "query": query,
                        "poster": video.get("image") or video.get("poster", ""),
                        "line": keyword,
                    }
                    if os.path.basename(path) in have:
                        continue
                    if self.download_video(video, path):
                        kept.append(path)
                        self._mark_used(video.get("id", 0), keyword)
                        fresh += 1
                if fresh:
                    print(f"  Refetch replaced {fresh} banned clip(s).")
                    kept, banned = self._ban_repeats(kept, topic or keyword)
            downloaded = kept
            if downloaded:
                self._record_history(downloaded, topic or keyword)
            elif banned:
                print(f"  Line '{keyword}': every candidate already aired — "
                      f"aborting honestly instead of repeating.")
        return downloaded

    def _drop_blank_clips(self, paths: List[str], line_text: str = "") -> List[str]:
        """Refuse footage whose picture is a flat field, using indexed pixels.

        This is the one job the index proved at: of 112 shipped lines, 9 aired a
        frame the index calls near-blank (a flat maroon field ran under a line
        about auction prices). A blank frame is not a judgement call about
        relevance -- it is a frame with nothing in it, and cosine can rank it
        above real footage because a flat colour is easy to match to an abstract
        sentence. Never starves the line: if everything is flagged, the footage
        stays and the finding is reported instead. No-ops without an index.
        """
        try:
            if not paths:
                return paths
            import clip_index
            if not clip_index.load():
                return paths
            dead = [p for p in paths
                    if (clip_index.stats_for(os.path.basename(p)) or {}).get("blank")]
            if not dead:
                return paths
            keep = [p for p in paths if p not in dead]
            if not keep:
                print(f"  Blank check: all {len(paths)} clip(s) for "
                      f"'{line_text[:26]}' are flat frames -- airing anyway, "
                      f"the line has nothing else.")
                _rank_dark(f"all-blank line: {line_text[:40]}")
                return paths
            print(f"  Blank check: dropped {len(dead)}/{len(paths)} flat-frame "
                  f"clip(s): {os.path.basename(dead[0])[:34]}")
            return keep
        except Exception as _eBC:  # noqa: BLE001
            _rank_dark(f"blank-check: {type(_eBC).__name__}: {_eBC}")
            return paths

    def _pool_pixel_clips(self, line_text: str, keyword: str, count: int,
                          topic: str = "", section: str = "") -> List[str]:
        """Pick this line's clips from the pool by what they SHOW.

        The pool is ~5174 files whose only surviving content record is the
        search query in their name, and median clips per query is 1 -- so a line
        asking for "cleaning supplies" can only ever see the one clip already
        named that, whatever is in its pixels. Measured 2026-12-14 on 199 shipped
        lines from 14 videos whose cut sheets were verified against their own
        mp4s: the clip that aired ranked 0.450 of the way through the clips that
        video itself used (chance = 0.500) and averaged 0.2226 against its own
        sentence, which is the ~88th percentile of provably UNRELATED pairs.
        Selection was carrying no visual information about the line.

        clip_index.search() asks the question the filename cannot: rank every
        clip in the pool by cosine similarity to this sentence. Empty means
        UNMEASURED (no index, model down, nothing clears the bar) and the caller
        must fall through to the normal ladder rather than accept junk.

        Picks obey the same repeat law as downloads -- shipped footage never
        airs twice, whatever door it enters through -- and never re-uses a clip
        across two lines of the same video.

        This is a FALLBACK, called only when the targeted-query ladder returned
        nothing. Compared by eye on 10 lines where it could have fired: 3 picks
        were better than what aired, 5 worse. Cosine ranks "a table" above
        "painting the table". Ranking footage by what it shows is sound;
        choosing it over footage chosen for the specific referent is not.
        """
        try:
            import clip_index
            if not line_text:
                return []
            bar = CLIP_STRONG_BAR if (section or "").lower() == "hook" \
                else CLIP_AIR_BAR
            taken = set(getattr(self, "_pixel_taken", ()))
            cands = clip_index.search(line_text, k=max(24, count * 8))
            paths, scored = [], []
            for name, s in cands:
                if s < bar or name in taken:
                    continue
                p = os.path.join(self.assets_folder, name)
                if os.path.exists(p):
                    paths.append(p)
                    scored.append((p, s))
                if len(paths) >= count * 2:
                    break
            if not paths:
                return []
            kept, banned = self._ban_repeats(paths, topic or keyword)
            if not kept:
                print(f"  Pool pixels: {len(paths)} match '{keyword[:26]}' but "
                      f"all already aired.")
                return []
            # One indexed frame is a hint, not a verdict. Measured on 6 lines
            # where the index pick was compared to the aired clip by eye: 4 were
            # clearly better (an actual floor plan for a line about a floor
            # plan), 1 was worse -- CLIP preferred a bag of cash to a phone
            # showing an eBay listing, because cash is a salient object and
            # "sells on eBay" is a claim about a transaction. So the index
            # RANKS and the existing two-frame judge on the real mp4 CONFIRMS.
            # note_clip_matches runs inside that judge, so the score lands in
            # the ledger the cut sheet stopped writing in November.
            try:
                confirmed = self._rerank_downloaded(kept[:count * 2], line_text,
                                                    tag=(section or "body")[:8])
            except Exception:  # noqa: BLE001
                confirmed = []
            if not confirmed:
                print(f"  Pool pixels: {len(kept)} candidate(s) for "
                      f"'{keyword[:24]}' failed frame confirmation.")
                return []
            kept = confirmed[:count]
            bypath = {p: s for p, s in scored}
            for p in kept:
                self._pixel_taken.add(os.path.basename(p))
                self.clip_meta[p] = {
                    "id": os.path.basename(p), "query": keyword,
                    "poster": "", "line": line_text[:160],
                    "source": "pool-pixel",
                    "clip_score": round(bypath.get(p, 0.0), 3)}
            print(f"  Pool pixels: {len(kept)}/{count} clip(s) for "
                  f"'{keyword[:24]}' (indexed {max(bypath.values()):.2f}, "
                  f"bar {bar:.2f}).")
            return kept
        except Exception as _ePP:  # noqa: BLE001
            _rank_dark(f"pool-pixel: {type(_ePP).__name__}: {_ePP}")
            return []

    def _rerank_downloaded(self, paths: List[str], line_text: str,
                               refs=(), tag: str = "") -> List[str]:
        """Stage 2 AI gate: judge the actual mp4 bytes, not posters.

        Batched: 2 frames per clip (early+late catches action a mid-frame
        misses), ONE CLIP forward for the whole line, max-per-clip scoring.
        With YT refs (movies): 60% words + 40% look-vs-film blend.
        RANKS candidates and refuses only flat frames (CLIP_VOID_BAR); abstains
        silently without torch. It does not fail a clip for scoring 0.22, because
        0.22 is where correct footage sits. Relevance ordering first, absolute
        verdicts only where the instrument can actually support one.
        """
        try:
            from visual_matcher import available, _extract_frames, score_images
            if not available() or len(paths) <= 1:
                _rank_dark("model unavailable or a single clip")
                return paths
            import os as _os
            from collections import defaultdict
            frame_of: dict = {}
            tmps: list = []
            for p in paths:
                for fr in _extract_frames(p, n=2):
                    frame_of[fr] = p
                    tmps.append(fr)
            if not tmps:
                _rank_dark("no frame could be extracted")
                return paths
            scores = score_images(line_text, tmps)
            best_of: dict = defaultdict(float)
            for t in tmps:
                p = frame_of[t]
                s = scores.get(t, 0.0) or 0.0
                if s > best_of[p]:
                    best_of[p] = s
            if refs:
                # Look-vs-film blend BEFORE temp frames are deleted: winning
                # frames must resemble the real movie, not just the words.
                # One extra batched forward.
                try:
                    from visual_matcher import reference_scores
                    look = reference_scores(tmps, list(refs))
                    look_best: dict = defaultdict(float)
                    for t in tmps:
                        s = look.get(t, 0.0) or 0.0
                        if s > look_best[frame_of[t]]:
                            look_best[frame_of[t]] = s
                    best_of = {p: round(0.6 * best_of.get(p, 0.0)
                                        + 0.4 * look_best.get(p, 0.0), 3)
                               for p in paths}
                except Exception:  # noqa: BLE001
                    pass
            for t in tmps:
                try:
                    _os.remove(t)
                except Exception:  # noqa: BLE001
                    pass
            scored = [(p, best_of.get(p, 0.0)) for p in paths]
            if (tag or "").lower() == "hook":
                # Until now the log printed only the BEST score, so a weak
                # clip under the first sentence was invisible to everyone but
                # a viewer. The hook is the one line worth naming files for.
                for _p, _s in sorted(scored, key=lambda x: -x[1]):
                    print(f"    hook clip "
                          f"{os.path.basename(str(_p))[:30]:30s} {_s:.2f}")
            # extraction failures abstain at 0.0 — never fail a clip unjudged
            scored.sort(key=lambda x: -x[1])
            note_clip_matches(scored, line_text, tag)
            judged = [(p, s) for p, s in scored if s]
            if judged:
                best = judged[0][1]
                # Labels are percentiles of the two measured distributions, not
                # adjectives. "decent" at 0.22 was the 88th percentile of
                # unrelated pairs; the median of footage that was actually RIGHT
                # for its sentence is also 0.220. Say which distribution a number
                # came from or the word means nothing.
                _lbl = ("above p90 of unrelated" if best >= CLIP_UNRELATED_P90
                        else "at the median of correct footage"
                        if best >= CLIP_CORRECT_MEDIAN
                        else "below p5 of correct footage"
                        if best < CLIP_CORRECT_P5 else "inside the overlap")
                print(f"  Video-level match: best {best:.2f} ({_lbl}).")
                if best < CLIP_CORRECT_MEDIAN:
                    print("  Video-level warning: this line's best clip sits "
                          f"below where correct footage usually lands "
                          f"({CLIP_CORRECT_MEDIAN}); the picture may not show it.")
                # RANK, do not gate. Dropping everything under an absolute bar
                # was measured to destroy 75% of correct clips to catch 89% of
                # unrelated ones -- a filter whose casualties are mostly the
                # footage it exists to protect. So only a void is refused; the
                # rest stay in score order and the renderer takes the top ones.
                keep = [p for p, s in judged if s >= CLIP_VOID_BAR]
                if not keep:
                    print(f"  Weak line: every clip for this sentence is a flat "
                          f"frame; airing the best of {len(judged)} "
                          f"({judged[0][1]:.2f}).")
                    keep = [judged[0][0]]
                dropped = len(paths) - len(keep)
                if dropped:
                    print(f"  Dropped {dropped} void clip(s) before render.")
                return keep
            return paths
        except Exception as _eRR:  # noqa: BLE001
            _rank_dark(f"{type(_eRR).__name__}: {_eRR}")
            return paths
    
    def get_videos_for_script(self, script: List[Dict], videos_per_line: int = 2,
                                topic: str = "", niche: str = "",
                                visual: bool = True,
                                stop_event=None,
                                deadline: float = 0.0) -> Dict[str, List[str]]:
        result = {}
        # Fresh run, fresh rate-limit ledger for the circuit breaker.
        self._pexels_429s = 0
        self._pexels_cutoff = False
        # Custom clips (YOUR footage, YOUR risk call): assets/custom/<slug>/
        # mp4s are claimed first, round-robin across lines, still unique and
        # still QA-judged downstream. Dropped movie clips, screen recordings,
        # anything — the app prefers them over stock, never the reverse.
        import re as _re
        slug = _re.sub(r"[^a-z0-9]+", "_", (topic or "").lower()).strip("_")[:80]
        custom_pool = []
        try:
            cdir = os.path.join(self.assets_folder, "custom", slug)
            if os.path.isdir(cdir):
                custom_pool = sorted(
                    os.path.join(cdir, f) for f in os.listdir(cdir)
                    if f.lower().endswith(".mp4")
                    and os.path.getsize(os.path.join(cdir, f)) > 50000)
                for p in custom_pool:
                    self.clip_meta[p] = {"id": f"custom_{os.path.basename(p)}",
                                         "query": "custom", "poster": "",
                                         "line": "custom"}
                if custom_pool:
                    print(f"  Custom clips: {len(custom_pool)} file(s) from "
                          f"assets/custom/{slug}/ (preferred over stock).")
        except Exception:  # noqa: BLE001
            custom_pool = []
        # Movies: one YouTube look-target fetch per video (100 quota units),
        # shared by all lines. Anything else: no refs, text-only QA.
        refs = []
        if visual and (niche or "").lower() == "movies":
            refs = self._fetch_yt_refs(topic, max_n=5)

        print(f"\n--- Sourcing video clips for {len(script)} script lines ---")

        # Global monotony guard: same keyword on 4 lines = same-idea B-roll
        # (proven: 4x projector on Shrek). Repeats rotate to an unused
        # audience visual / synonym so every line looks different.
        used_keywords: set = set()
        # Clips claimed by pixel search this run, so two lines of one video can
        # never air the same frame.
        self._pixel_taken = set()
        for line in script:
            if stop_event is not None and stop_event.is_set():
                raise RuntimeError("STOPPED_BY_USER")
            keyword = line['keyword']
            line_text = line['text']
            if keyword.lower() in used_keywords:
                alt = ""
                try:
                    from content_gen import parse_topic as _pt
                    _aud = self._norm_audience(_pt(topic or "")["audience"])
                    for cand in self._audience_visuals(_aud):
                        if cand.lower() not in used_keywords:
                            alt = cand
                            break
                except Exception:  # noqa: BLE001
                    alt = ""
                if not alt:
                    for cand in (f"{keyword} scene", f"{keyword} detail",
                                 f"{keyword} wide shot"):
                        if cand.lower() not in used_keywords:
                            alt = cand
                            break
                if alt:
                    print(f"  Keyword rotation: '{keyword}' reused — "
                          f"searching '{alt}' instead.")
                    keyword = alt
            used_keywords.add(keyword.lower())

            count = videos_per_line
            if line.get('section') == 'hook':
                count = max(3, videos_per_line)
            elif line.get('section') == 'cta':
                count = max(2, videos_per_line - 1)

            # The targeted query runs FIRST. Measured 2026-12-14 on the 20
            # shipped lines the pixel index could answer at all: its picks beat
            # the aired clip's score in 20/20 (median +0.055) and were the
            # better PICTURE in 3/10. It chose olive oil for "use 30-psi spray",
            # a man eating for "paint the table", dishwashing for "paper plate
            # line", a drill for "bookmark this guide" -- and the visually
            # CORRECT primer clip scored 0.178, below every bar in this file.
            # CLIP cosine rewards a sentence's topical gist, not its referent,
            # so a filename born from a targeted query is stronger evidence of
            # intent than the nearest pixel. Pixels keep the two votes they do
            # earn: refuse footage that is blank, and fill a line nothing else
            # can fill.
            paths = self.download_videos(keyword, count=count,
                                         extra_queries=line.get('keywords', []),
                                         topic=topic or line_text, niche=niche,
                                         line_text=line_text, visual=visual,
                                         deadline=deadline,
                                         section=line.get('section', ''),
                                         visual_query=str(line.get('visual', '')
                                                          or ''),
                                         refs=refs)
            paths = self._drop_blank_clips(paths, line_text)
            if not paths:
                paths = self._pool_pixel_clips(
                    line_text, keyword, count, topic=topic or "",
                    section=line.get('section', ''))
            if custom_pool:
                # Custom first: pop from the shared pool (round-robin),
                # stock fills the rest. Custom files skip re-download and
                # the used-ledger still bans repeats.
                take = min(len(custom_pool), count)
                mine = [custom_pool.pop(0) for _ in range(take)]
                for p in mine:
                    self._mark_used(f"custom_{os.path.basename(p)}", keyword)
                paths = (mine + paths)[:max(count, len(mine))]
            result[line_text] = paths

            time.sleep(0.1)

        # No borrowing, no repeats: a line the ladder couldn't fill stays
        # empty, and the pipeline aborts before rendering rather than
        # showing unrelated footage.
        try:
            if result and all(not _v for _v in result.values()):
                print("   !!! FOOTAGE LADDER EMPTY (Pexels+Pixabay+cache dry)"
                      " — holding before render, never shipping visual-less.")
                from failreceipt import emit as _emitR
                _emitR("footage", "all-pools-dry", "abort-before-render", -1.0)
        except Exception:  # noqa: BLE001
            pass
        return result
    
    def fetch_posters(self, dest_dir: str) -> Dict[str, str]:
        """Download poster frames for sourced clips. Returns {clip_path: poster_path}."""
        import requests as _rq
        os.makedirs(dest_dir, exist_ok=True)
        out = {}
        seen_urls = {}

        def _one(clip_path, url, name):
            if not url:
                return
            if url in seen_urls:
                out[clip_path] = seen_urls[url]
                return
            dest = os.path.join(dest_dir, name)
            try:
                r = _rq.get(url, timeout=20)
                r.raise_for_status()
                with open(dest, "wb") as f:
                    f.write(r.content)
                if os.path.getsize(dest) > 3000:
                    seen_urls[url] = dest
                    out[clip_path] = dest
            except Exception:  # noqa: BLE001
                pass

        with ThreadPoolExecutor(max_workers=6) as ex:
            futs = []
            for clip_path, meta in self.clip_meta.items():
                url = (meta or {}).get("poster", "")
                vid = str((meta or {}).get("id", "x"))
                futs.append(ex.submit(_one, clip_path, url, f"poster_{vid}.jpg"))
            for _ in as_completed(futs):
                pass
        return out

    def cleanup_old_cache(self, max_age_days: int = 30):
        now = time.time()
        max_age = max_age_days * 86400

        to_remove = []
        for key, data in self.cache.get("downloads", {}).items():
            if now - data.get("timestamp", 0) > max_age:
                removed = True
                for path in data.get("paths", []):
                    if os.path.exists(path):
                        try:
                            os.remove(path)
                        except OSError:
                            removed = False
                if removed:
                    to_remove.append(key)
        
        for key in to_remove:
            del self.cache["downloads"][key]
        
        self._save_cache()
        print(f"Cleaned up {len(to_remove)} old cache entries.")

if __name__ == "__main__":
    sourcer = VideoSourcingSystem()
    test_script = [
        {"text": "Hook line", "keyword": "modern ai agency office", "section": "hook"},
        {"text": "Method line", "keyword": "digital blueprint strategy", "section": "method"},
        {"text": "Step 1", "keyword": "old outdated business website", "section": "step"},
        {"text": "Step 2", "keyword": "fast coding screen", "section": "step"},
        {"text": "Step 3", "keyword": "payment notification smartphone", "section": "step"},
        {"text": "Proof", "keyword": "business growth graph", "section": "proof"},
        {"text": "CTA", "keyword": "youtube comment section", "section": "cta"}
    ]
    result = sourcer.get_videos_for_script(test_script, videos_per_line=2)
    for k, v in result.items():
        print(f"  {k[:40]}: {len(v)} videos")