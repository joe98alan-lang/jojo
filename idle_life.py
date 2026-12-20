"""JOJO idle life: when the cameras are down, the company stays human.

A light daemon (server thread, every 5 min): 2-4 bus lines per pass, so
Talk / Eye / Map stay alive with thinking, expressing and learning —
all aimed at the company's success. Strict house rules:

- Cameras rolling (.run_lock held) = total silence. Renders own the box.
- Zero quota, zero network: file reads only (lessons, KPI, tasks,
  memory). No scout, no channel pulls, no exams, no synthesis.
- Lessons file at most one per pass, only for genuine repeat-fail
  patterns, deduped against today's ledger.
- Never raises out of any function.

Run:  python idle_life.py --once   (single pass, prints what was said)
"""

import argparse
import datetime as _dt
from pathlib import Path as _P

BASE = _P(__file__).resolve().parent
STATE_FILE = BASE / "output" / ".idle_state.json"

_HANDS = ("scout", "script", "voice", "clips", "render", "sound",
          "merge", "upload", "qa", "fixer")


def _today():
    try:
        return _dt.date.today().isoformat()
    except Exception:  # noqa: BLE001
        return "unknown-date"


def working() -> bool:
    """True while any render holds the cross-process lock. Never raises."""
    try:
        from proc import locked as _locked
        _held, _ = _locked()
        return bool(_held)
    except Exception:  # noqa: BLE001
        return False


def _rotation() -> int:
    """Persisted round-robin counter. Never raises."""
    try:
        from safe_state import read_json, write_json
        _st = read_json(str(STATE_FILE), {}) or {}
        _i = int(_st.get("idx", 0) or 0)
        write_json(str(STATE_FILE), {"idx": _i + 1, "date": _today()})
        return _i
    except Exception:  # noqa: BLE001
        return 0


def _lessons_today(agent: str) -> int:
    """Lessons this agent filed today. Never raises."""
    try:
        from studio_agents import load_lessons
        _n = 0
        for _e in load_lessons(200) or []:
            try:
                if str(_e.get("time", "")) == _today() and \
                   str(_e.get("agent", "")).lower() == agent:
                    _n += 1
            except Exception:  # noqa: BLE001
                continue
        return _n
    except Exception:  # noqa: BLE001
        return 0


def _evidence(agent: str) -> str:
    """One true number from this agent's bench. Never raises."""
    try:
        if agent == "clips":
            _n = 0
            try:
                _mid = _dt.datetime.now().replace(hour=0, minute=0,
                                                  second=0, microsecond=0)
                for _p in (BASE / "assets" / "videos").glob("*.mp4"):
                    try:
                        if _dt.datetime.fromtimestamp(
                                _p.stat().st_mtime) >= _mid:
                            _n += 1
                    except Exception:  # noqa: BLE001
                        continue
            except Exception:  # noqa: BLE001
                pass
            return f"my pool took {_n} fresh clips today"
        if agent in ("render", "merge"):
            return f"{_today_videos()} finals standing in the vault today"
        if agent == "upload":
            try:
                from main import load_uploads
                _ups = load_uploads() or []
                _td = sum(1 for _e in _ups
                          if str(_e.get("time", "")).startswith(_today()))
                return (f"{len(_ups)} videos on the channel, {_td} today")
            except Exception:  # noqa: BLE001
                pass
        if agent == "scout":
            try:
                import json as _js3
                _snaps = _js3.loads(
                    (BASE / "output" / ".scout_snaps.json").read_text(
                        encoding="utf-8", errors="replace") or "{}") or {}
                return f"watching {len(_snaps)} days of demand snaps"
            except Exception:  # noqa: BLE001
                pass
        if agent == "fixer":
            try:
                import shutil as _sh2
                _free = _sh2.disk_usage(
                    str(BASE / "output")).free // 10**9
                return f"realm holds {_free}GB free, nothing rots"
            except Exception:  # noqa: BLE001
                pass
        _l = _lessons_today(agent)
        return f"{_l} lesson(s) filed today" if _l else \
            "my bench is clean today"
    except Exception:  # noqa: BLE001
        return "my bench holds"


def _today_videos() -> int:
    """Finals rendered today. Never raises."""
    try:
        _mid = _dt.datetime.now().replace(hour=0, minute=0, second=0,
                                          microsecond=0)
        _n = 0
        for _p in (BASE / "output").glob("*_final.mp4"):
            try:
                if _dt.datetime.fromtimestamp(
                        _p.stat().st_mtime) >= _mid:
                    _n += 1
            except Exception:  # noqa: BLE001
                continue
        return _n
    except Exception:  # noqa: BLE001
        return 0


def _repeat_failer():
    """(agent, fails) with 2+ fails in the last 7 days, or (None, 0).
    Ancient stumbles stay buried. Never raises."""
    try:
        import json as _js2
        _f = BASE / "output" / ".agent_tasks.jsonl"
        if not _f.exists():
            return None, 0
        try:
            _cut = (_dt.datetime.now() - _dt.timedelta(days=7)).date()
        except Exception:  # noqa: BLE001
            _cut = None
        _fails: dict = {}
        for _ln in _f.read_text(encoding="utf-8",
                                errors="replace").splitlines()[-300:]:
            try:
                _e = _js2.loads(_ln)
                if _e.get("ok") is False:
                    try:
                        if _cut is not None and str(_e.get("date", "")):
                            if _dt.date.fromisoformat(
                                    str(_e.get("date"))) < _cut:
                                continue
                    except Exception:  # noqa: BLE001
                        pass
                    _a = str(_e.get("agent", "")).lower()
                    _fails[_a] = _fails.get(_a, 0) + 1
            except Exception:  # noqa: BLE001
                continue
        for _a in sorted(_fails, key=lambda k: -_fails[k]):
            if _fails[_a] >= 2 and _a in _HANDS:
                return _a, _fails[_a]
        return None, 0
    except Exception:  # noqa: BLE001
        return None, 0


def _taught_today(agent: str, prefix: str) -> bool:
    """Lesson with this prefix already filed today by agent. Never raises."""
    try:
        from studio_agents import load_lessons
        for _e in load_lessons(120) or []:
            try:
                if str(_e.get("time", "")) != _today():
                    continue
                if str(_e.get("agent", "")).lower() != agent:
                    continue
                if str(_e.get("lesson", "")).startswith(prefix):
                    return True
            except Exception:  # noqa: BLE001
                continue
        return False
    except Exception:  # noqa: BLE001
        return False


def idle_once() -> dict:
    """One idle pass: think, express, learn. Returns what happened.
    Never raises."""
    try:
        if working():
            return {"state": "working", "said": []}
        from studio_agents import build_crew, load_lessons, ACADEMY
        _crew, _bus = build_crew(run_exams=False)
        _fm = _crew.get("foreman")
        if _fm is None:
            return {"state": "empty", "said": []}
        _said: list = []

        def _say(agent, body):
            # Chatter cap: 3 lines per pass, then silence. FAILs already
            # spoke first (mode forced below); everything after is counts.
            try:
                if len(_said) >= 3:
                    return
                _a = _crew.get(agent)
                if _a is None:
                    return
                _a.say("all", "idle", str(body)[:220])
                _said.append(agent)
            except Exception:  # noqa: BLE001
                pass

        def _exchange(first, second, opener):
            """Two hands, three lines, one thread: opener speaks, second
            answers with bench evidence quoting the first, opener commits.
            Real back-and-forth, not solo sentences."""
            try:
                if _crew.get(first) is None or _crew.get(second) is None:
                    return
                _say(first, opener)
                _ev = _evidence(second)
                _quote = str(opener).split("—")[0].strip()[:60]
                _say(second, f"{first.capitalize()}, heard — "
                             f"'{_quote}'. From my bench: {_ev}, "
                             f"for the company")
                _say(first, f"noted, {second} — we both pull for the "
                             f"company then")
            except Exception:  # noqa: BLE001
                pass

        def _pair(i):
            _names = [n for n in _HANDS if _crew.get(n) is not None]
            if len(_names) < 2:
                return _names + _names
            _a = _names[i % len(_names)]
            _b = _names[(i + 3) % len(_names)]
            return (_a, _b) if _a != _b else (_a, _names[(i + 4) %
                                                        len(_names)])

        # One counter per pass — derived offsets below. Calling _rotation()
        # repeatedly used to skip modes and race parallel --once runs.
        _base = _rotation()
        _mode = _base % 6
        # KEEPERS #13: idle speaks on repeat-fail patterns + counts only.
        # A repeat-failer forces mode 2 (FAILs unmissable); otherwise one
        # counts line and silence. Signal over ceremony.
        try:
            _rf, _rn = _repeat_failer()
        except Exception:  # noqa: BLE001
            _rf, _rn = None, 0
        if _rf:
            _mode = 2
        elif _mode != 2:
            try:
                _nv = _today_videos()
            except Exception:  # noqa: BLE001
                _nv = 0
            try:
                from studio_agents import load_lessons as _llC
                _les_today = sum(
                    1 for _e in (_llC(200) or [])
                    if str(_e.get("time", "")) == _today())
            except Exception:  # noqa: BLE001
                _les_today = 0
            _say("foreman", f"counts: {_nv} video(s), {_les_today} "
                            f"lesson(s) today — quiet shop, clean ledger")
            return {"state": "idle", "said": _said}
        if _mode == 0:
            # Foreman: saga + today's score, success-facing.
            try:
                _n = _today_videos()
                _say("foreman", f"clubhouse minds: {_n} video(s) shipped "
                                f"today — the next one pays for all of us")
            except Exception:  # noqa: BLE001
                pass
        elif _mode == 1:
            # Weakest link vows — then a peer answers with evidence.
            try:
                from company import _load_kpi
                _day = (_load_kpi() or {}).get(_today(), {}) or {}
                _rank = sorted(
                    ((n, (v or {}).get("total", 0)) for n, v in _day.items()
                     if n in _HANDS), key=lambda kv: kv[1])
                if _rank:
                    _w, _s = _rank[0]
                    _others = [n for n in _HANDS
                               if n != _w and _crew.get(n) is not None]
                    _peer = _others[(_base + 1) % len(_others)] \
                        if _others else "foreman"
                    _exchange(_w, _peer,
                              f"my numbers are the floor ({_s}) — "
                              f"tomorrow I outwork them, for the company")
                else:
                    _say("foreman", "everyone's unmeasured today — "
                                    "exams at dawn prove it again")
            except Exception:  # noqa: BLE001
                pass
        elif _mode == 2:
            # Repeat-fail learning: the stumbling hand names its fix and
            # files it — mistakes become curriculum, not repeats.
            try:
                _who, _n = _repeat_failer()
                if _who and _crew.get(_who) is not None:
                    _fix = (f"I stumbled {_n}x lately — next time I "
                            f"check twice before I sign, for the company")
                    if not _taught_today(_who, "I stumbled"):
                        try:
                            from studio_agents import teach
                            teach(_who, _fix)
                        except Exception:  # noqa: BLE001
                            pass
                    _others2 = [n for n in _HANDS
                                if n != _who and _crew.get(n) is not None]
                    _peer2 = _others2[(_base + 2) % len(_others2)] \
                        if _others2 else "foreman"
                    _exchange(_who, _peer2, _fix)
                else:
                    _say("qa", "no repeats on my watch — the ledger "
                               "is clean today")
            except Exception:  # noqa: BLE001
                pass
        elif _mode == 3:
            # Study voice: one hand teaches one academy line it lives by —
            # then quotes today's research focus (actually read from its
            # brief file, on the record) — then a peer asks how it held.
            try:
                _a3, _b3 = _pair(_base + 3)
                _ls = list((ACADEMY or {}).get(_a3, []) or [])
                if _ls:
                    _line = _ls[(_base + 4) % len(_ls)]
                    _say(_a3, f"living it: {_line}"[:220])
                    try:
                        import datetime as _dtS
                        _bf = (BASE / "output" / ".research" /
                               f"{_dtS.date.today().isoformat()}_{_a3}.txt")
                        if _bf.exists():
                            _bt = _bf.read_text(encoding="utf-8",
                                                errors="replace")
                            _focus = ""
                            for _ln in _bt.splitlines():
                                if _ln.startswith("Focus:"):
                                    _focus = _ln[6:].strip()[:140]
                                    break
                            if _focus:
                                _say(_a3, f"from today's reading: {_focus}")
                    except Exception:  # noqa: BLE001
                        pass
                    _ev3 = _evidence(_b3)
                    _say(_b3, f"tested you today, {_a3} — held? "
                              f"My bench: {_ev3}")
                    _say(_a3, f"held, {_b3} — tomorrow sharper, "
                              f"for the company")
            except Exception:  # noqa: BLE001
                pass
        elif _mode == 4:
            # Discuss the latest lesson: two stage-lens takes + ruling.
            try:
                _mem = [e for e in (load_lessons(30) or [])
                        if str(e.get("time", "")) == _today()]
                if _mem:
                    _lat = _mem[-1]
                    _ago = str(_lat.get("agent", "crew"))
                    _les = str(_lat.get("lesson", ""))[:90]
                    _a4, _b4 = _pair(_base + 5)
                    _say(_a4, f"on {_ago}'s lesson — '{_les}': "
                              f"my bench says {_evidence(_a4)}")
                    _say(_b4, f"and mine says {_evidence(_b4)} — "
                              f"we both learn it")
                    _say("foreman", f"ruled: {_ago}'s lesson stands — "
                                    f"the company keeps it")
                else:
                    _say("foreman", "quiet ledger today — the next "
                                    "lesson is one render away")
            except Exception:  # noqa: BLE001
                pass
        else:
            # Company pulse: Fixer reports the realm, Foreman answers.
            try:
                import shutil as _sh
                _free = _sh.disk_usage(str(BASE / "output")).free // 10**9
                _vids = len(list((BASE / "output").glob("*_final.mp4")))
                _say("fixer", f"realm check: {_vids} finals kept, "
                               f"{_free}GB free — nothing rots here")
                _say("foreman", "noted — the vault funds the dream")
            except Exception:  # noqa: BLE001
                pass
        return {"state": "idle", "said": _said}
    except Exception as e:  # noqa: BLE001
        return {"state": f"failed honestly ({e})", "said": []}


def idle_forever(interval_s: int = 300) -> None:
    """Daemon loop for the server. Never raises out."""
    try:
        import time as _tt
        while True:
            try:
                idle_once()
            except Exception:  # noqa: BLE001
                pass
            try:
                _tt.sleep(max(60, int(interval_s or 300)))
            except Exception:  # noqa: BLE001
                return
    except Exception:  # noqa: BLE001
        pass


def start_idle_thread(interval_s: int = 300):
    """Fire-and-forget daemon for serve(). Never raises."""
    try:
        import threading as _th
        import time as _tt2

        def _loop():
            try:
                _tt2.sleep(120)
            except Exception:  # noqa: BLE001
                pass
            idle_forever(interval_s)

        _th.Thread(target=_loop, daemon=True).start()
    except Exception:  # noqa: BLE001
        pass


if __name__ == "__main__":
    _ap = argparse.ArgumentParser(description="JOJO idle life")
    _ap.add_argument("--once", action="store_true",
                     help="Single idle pass, print what was said.")
    _a = _ap.parse_args()
    _r = idle_once()
    print(_r)
    if _a.once:
        try:
            from studio_agents import read_talk
            for _m in read_talk(6) or []:
                print(f"   [{_m.get('t')}] {_m.get('from')}: "
                      f"{str(_m.get('body') or '')[:140]}")
        except Exception:  # noqa: BLE001
            pass
