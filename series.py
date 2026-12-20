"""Series autopilot: saved presets (niche + voice + schedule) that scout
their own topics and render while you sleep. One Series = one daily show.
Storage: output/.series.json. Never raises out of helpers.
"""
from pathlib import Path as _P
import datetime as _dtP

BASE = _P(__file__).resolve().parent


def _path():
    return BASE / "output" / ".series.json"


#: Does a scheduled ship wait for the owner's tap that morning? Off by default:
#: the crew ships and answers afterwards. Turn it back on per series.
MORNING_APPROVE_DEFAULT = False


def _brand_handle() -> str:
    """The house sentinel, read from content_gen instead of retyped here.

    Never raises: a series row still saves when content_gen cannot load, and an
    empty watermark is the same as the owner switching the stamp off.
    """
    try:
        from content_gen import BRAND_HANDLE
        return str(BRAND_HANDLE or "")
    except Exception:  # noqa: BLE001
        return ""


def load_all() -> dict:
    try:
        from safe_state import read_json
        d = read_json(str(_path()), {})
        return d if isinstance(d, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def save_all(data: dict) -> bool:
    try:
        from safe_state import write_json
        return bool(write_json(str(_path()), data))
    except Exception:  # noqa: BLE001
        return False


def save_series(name: str, cfg: dict) -> bool:
    """Persist a preset. cfg keys: niche, voice, clips, upload,
    reels_upload, watermark, stagger, visual, count, schedule ('HH:MM'
    daily or '' for manual), topic_mode ('scout' only for now).
    KEEPERS #12: every series carries its leash AS FLAGS, not memory:
    private_default (no scheduled-public stagger: a row that clears its gates
    publishes as soon as it is ready instead of waiting for a slot. Measured
    2026-12-15: the private/public decision is NOT made here -- upload_engine
    ships public only when a current bound gate PASS sits on the file, and
    private otherwise. This flag cannot loosen that.),
    morning_approve (scheduled runs need the morning approval file),
    no_expansion (a series never widens lanes/volume — step-8 per
    series). All default True; only the owner loosens them."""
    try:
        name = (name or "").strip()[:40] or "Untitled"
        all_s = load_all()
        all_s[name] = {
            "niche": cfg.get("niche", "Finance"),
            "voice": cfg.get("voice"),
            "clips": max(1, min(4, int(cfg.get("clips", 2) or 2))),
            "upload": bool(cfg.get("upload", False)),
            "reels_upload": bool(cfg.get("reels_upload", False)),
            # An UNSAVED field is not a watermark choice, and the literal brand
            # handle was the wrong default twice over: the UI reads this key as a
            # stamp on/off checkbox (app_qt.py: bool(s["watermark"])), and main.py
            # W-2 only resolves a LANE's own handle from the channel registry when
            # the value is the brand sentinel. A hard-coded string is neither, so a
            # second lane's series would have stamped main's handle on its frames.
            # Storing BRAND_HANDLE keeps the checkbox lit and lets the render
            # resolve the real handle; anything the owner typed stays verbatim.
            "watermark": (str(cfg.get("watermark") or "").strip()
                          or _brand_handle()),
            "stagger": bool(cfg.get("stagger", False)),
            "visual": bool(cfg.get("visual", True)),
            "count": max(1, min(5, int(cfg.get("count", 2) or 2))),
            "schedule": (cfg.get("schedule", "") or "").strip(),
            "last_run": (all_s.get(name, {}) or {}).get("last_run", ""),
            "private_default": bool(cfg.get("private_default", True)),
            "morning_approve": bool(cfg.get(
                "morning_approve", MORNING_APPROVE_DEFAULT)),
            "no_expansion": bool(cfg.get("no_expansion", True)),
        }
        return save_all(all_s)
    except Exception:  # noqa: BLE001
        return False


def delete_series(name: str) -> bool:
    """Remove a saved Series. The UI shows a Delete button, so the module has
    to have one. Never raises."""
    try:
        name = (name or "").strip()[:40]
        all_s = load_all()
        if name not in all_s:
            return False
        all_s.pop(name, None)
        return save_all(all_s)
    except Exception:  # noqa: BLE001
        return False


def leash(series: dict) -> dict:
    """Backfill the leash on presets saved before flags existed.
    Returns the series with all three flags present. Never raises.

    `morning_approve` was changed to default OFF on 2026-12-15. It used to
    default True, which meant every scheduled series rendered overnight and then
    waited for one tap from the owner each morning before it could ship -- the
    daily check-in he ordered removed. The mechanism stays, per series, for
    anyone who wants the hold; only the default moved. Measured first: this
    machine has 0 saved series, so nothing silently changed under him.
    """
    try:
        _s = dict(series or {})
        for _k in ("private_default", "no_expansion"):
            if _k not in _s:
                _s[_k] = True
        if "morning_approve" not in _s:
            _s["morning_approve"] = MORNING_APPROVE_DEFAULT
        return _s
    except Exception:  # noqa: BLE001
        return {"private_default": True,
                "morning_approve": MORNING_APPROVE_DEFAULT,
                "no_expansion": True}


def morning_approved(name: str) -> bool:
    """Morning approval for a scheduled series run: today's approval
    file names the series. No file = no scheduled public — rows wait.
    Never raises."""
    try:
        import datetime as _dtL
        _p = (BASE / "output" /
              f".series_approved_{_dtL.date.today().isoformat()}.json")
        if not _p.exists():
            return False
        import json as _jL
        _ap = _jL.loads(_p.read_text(encoding="utf-8")) or {}
        return bool((_ap.get("series", {}) or {}).get(str(name), False))
    except Exception:  # noqa: BLE001
        return False


def approve_series(name: str) -> bool:
    """Owner morning approval: marks this series approved for today.
    One tap, one day, one series. Never raises."""
    try:
        import datetime as _dtA
        import json as _jA
        _p = (BASE / "output" /
              f".series_approved_{_dtA.date.today().isoformat()}.json")
        _ap = {}
        try:
            _ap = _jA.loads(_p.read_text(encoding="utf-8")) or {}
        except Exception:  # noqa: BLE001
            pass
        _ap.setdefault("series", {})[str(name)] = True
        from safe_state import write_json
        return bool(write_json(str(_p), _ap))
    except Exception:  # noqa: BLE001
        return False


#: How wide the series may LOOK for a topic before it runs one. Reading is
#: not producing: no_expansion caps the videos a series ships, never the
#: candidates it weighs. Measured 2026-12-15: a 4-topic scout delivered 0/4,
#: and every park said the same thing -- the topic had no readable evidence
#: base, so the script door refused before rendering anything.
PROBE_WAIT_SEC = 150
PROBE_MIN_FACTS = 3
PROBE_MAX_CANDIDATES = 12

#: How many evidence parks one topic is allowed to collect in a day before the
#: queue stops handing it another click. Measured 2026-12-15: the same three
#: topics were scouted, probed and parked four times across the afternoon --
#: 17:16 and 17:34 on "5 AI Tools Every Student MUST-TRY" for the identical
#: missing excerpt -- while the scout's other candidates never got read. A
#: topic that the evidence lane cannot feed today is not a topic to retry
#: tonight; it is a topic to swap out. Bounded and reversible: the count is per
#: calendar day, so tomorrow the topic is eligible again.
PROBE_DEFER_PARKS = 2


def evidence_parks_today(topic: str) -> int:
    """Parks this topic took today whose error names the evidence door.
    Reads output/.parked only; never raises; 0 when the pile is unreadable."""
    try:
        import json as _jP
        _want = str(topic or "").strip().lower()
        if not _want:
            return 0
        _today = _dtP.date.today().isoformat()
        _n = 0
        for _p in (_P(__file__).resolve().parent / "output"
                   / ".parked").glob("*.json"):
            try:
                _d = _jP.loads(_p.read_text(encoding="utf-8")) or {}
                if str(_d.get("topic") or "").strip().lower() != _want:
                    continue
                if not str(_d.get("time") or "").startswith(_today):
                    continue
                _err = str(_d.get("error") or "").lower()
                if "evidence required" in _err or "evidence gap" in _err:
                    _n += 1
            except Exception:  # noqa: BLE001
                continue
        return _n
    except Exception:  # noqa: BLE001
        return 0


def resolve_topics(series: dict) -> list:
    """Fresh scouted topics for a run (excludes shipped). Never raises.

    Topics are pre-qualified against the research lane the pipeline is about
    to use, because the pipeline refuses to draft without evidence: scouting
    four headlines and rendering zero videos is a night lost to a choice that
    was knowable in nine seconds. gather() caches, so a topic that qualifies
    here costs the run nothing extra.
    """
    try:
        from scout_engine import scout
        import time as _tR
        niche = series.get("niche", "Finance")
        want = max(1, min(5, int(series.get("count", 2) or 2)))
        cands = list(scout(niche, limit=want * 3)[:PROBE_MAX_CANDIDATES])
        if not cands:
            return []
        try:
            from research_engine import gather
        except Exception:  # noqa: BLE001
            return cands[:want]
        picked, _deadline = [], _tR.time() + PROBE_WAIT_SEC
        _deferred = []
        for _c in cands:
            if len(picked) >= want or _tR.time() > _deadline or not _c:
                break
            _stalled = evidence_parks_today(str(_c))
            if _stalled >= PROBE_DEFER_PARKS:
                # It parked this topic twice today on the same missing excerpt;
                # a third click costs a draft and buys the same park.
                _deferred.append(str(_c))
                print(f"   Topic deferred: '{str(_c)[:48]}' parked "
                      f"{_stalled}x today on an evidence gap; giving the "
                      "click to a name the lane can feed.")
                continue
            try:
                _r = gather(str(_c), niche, budget=25.0)
                _n = len(_r.get("facts") or [])
            except Exception as _eG:  # noqa: BLE001
                print(f"   Topic probe failed on '{str(_c)[:40]}': "
                      f"{_eG.__class__.__name__}")
                continue
            if _n >= PROBE_MIN_FACTS:
                picked.append((_c, _n))
                print(f"   Topic ready: '{str(_c)[:48]}' ({_n} excerpts).")
            else:
                print(f"   Topic set aside: '{str(_c)[:48]}' has "
                      f"{_n} readable excerpt(s); the script door needs "
                      f"{PROBE_MIN_FACTS}.")
        if not picked:
            # An empty list means the series ships nothing tonight, which is
            # worse than shipping a topic that might yet find its evidence.
            print("   No topic cleared the evidence probe; running the "
                  "first scouted names and letting the gates decide.")
            return cands[:want]
        # Richest evidence first: when the night only has room for two of three
        # renders, the topic with eight readable excerpts ships before the one
        # with three. Measured 2026-12-15, a run that spent its whole quota
        # queueing on the weakest topic first delivered nothing at all.
        picked.sort(key=lambda t: -t[1])
        if _deferred:
            print(f"   Deferred {len(_deferred)} topic(s) that parked on "
                  "evidence today; order: richest evidence first.")
        return [t for t, _ in picked]
    except Exception:  # noqa: BLE001
        return []


def due_now(series: dict, now=None) -> bool:
    """Daily schedule hit: HH:MM matches and not run today. Never raises."""
    try:
        import datetime as _dt
        sched = (series.get("schedule", "") or "").strip()
        if not sched:
            return False
        now = now or _dt.datetime.now()
        if series.get("last_run") == now.date().isoformat():
            return False
        hh, mm = sched.split(":")
        return now.hour == int(hh) and now.minute == int(mm)
    except Exception:  # noqa: BLE001
        return False


def mark_run(name: str) -> None:
    try:
        import datetime as _dt
        all_s = load_all()
        if name in all_s:
            all_s[name]["last_run"] = _dt.date.today().isoformat()
            save_all(all_s)
    except Exception:  # noqa: BLE001
        pass
