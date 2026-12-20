"""JOJO Company engine: rooms, rituals, KPIs, clubhouse.



The building the crew works in. Rooms: Meeting Table (communicate),

Brainstorming (mandatory, collective vs QA), Studying (curriculum +

fresh research, per employee), Exam rooms (certify before the daily

deadline), Producing (renders), Leaderboard Clubhouse (daily top-3).

Table convenes on demand and once per sealed project.



KPIs (automatic, quiet): learning = exam results + lessons filed that

day; communication = bus messages + debate votes cast. Ledger:

output/.kpi.json. Clubhouse: output/.clubhouse.txt + .json.

Curriculum: output/.curriculum_<date>.json (academy + fresh research).

Research packs: output/.research/ (one fetched brief per agent per day,

cached). Never raises out of CLI.

Run: python company.py --table | --kpi | --clubhouse | --study-pack

     python company.py --exam-day | --battle

"""

import argparse

import datetime as _dt

import json as _json

import os as _os

from pathlib import Path as _P



BASE = _P(__file__).resolve().parent

KPI_FILE = BASE / "output" / ".kpi.json"

CLUB_TXT = BASE / "output" / ".clubhouse.txt"

CLUB_JSON = BASE / "output" / ".clubhouse.json"

ROOMS_LOG = BASE / "output" / ".rooms.jsonl"

RESEARCH_DIR = BASE / "output" / ".research"

RULES_FILE = BASE / "output" / ".forge" / "rules.json"



# Silence OS popups and console flashes at module load — every entry point.

try:

    from proc import silence_popups, reap_stale_workers

    silence_popups()

    try:

        from proc import silence_consoles

        silence_consoles()

    except Exception:

        pass

    _reaped = reap_stale_workers()

    if _reaped:

        print(f"Cleaned up {_reaped} stale render process(es).")

except Exception:

    pass



# Rule actuators: the ONLY things an office may change by itself, and

# the lines it may never cross. Anything else needs the owner's word.

# A rule change ships as flag + old path kept + one-click revert +

# drill assert; a change that can't revert can't land. Notes may

# never spend quota, publish, or delete — retries and re-renders

# only, PUBLIC stays human.

RULE_ACTUATORS = {

    "scout": {"may": "reorder diet weights",

              "never": "ship a list without quorum"},

    "clips": {"may": "ban footage IDs",

              "never": "delete ledger rows (tombstones only)"},

    "script": {"may": "edit template lines",

               "never": "prompt core without A/B proof"},

    "voice": {"may": "pin rate/pitch per voice",

              "never": "add voices"},

    "render": {"may": "cover text sizes/styles",

               "never": "fonts off the approved list"},

    "qa": {"may": "nudge pass/fail lines",

           "never": "disable a tooth"},

    "upload": {"may": "move schedule slots",

               "never": "privacy defaults"},

    "fixer": {"may": "revert any live rule",

              "never": "revert without a logged reason"},

}





def propose_rule(office: str, change: str, reversal: str,

                 metric: str) -> dict:

    """File a rule proposal: {office, change, reversal, metric}.

    Rejects unknowns, cross-office touches, and missing reversals —

    returns the row or a refusal reason. Proposals don't actuate;

    actuation reads live flags per office (wired one office at a

    time, each with its own proof run). Never raises."""

    try:

        _o = str(office or "").strip().lower()

        if _o not in RULE_ACTUATORS:

            return {"ok": False, "reason": f"unknown office '{office}'"}

        _ch = str(change or "").strip()[:200]

        _rv = str(reversal or "").strip()[:200]

        _mt = str(metric or "").strip()[:80]

        if not _ch:

            return {"ok": False, "reason": "empty change"}

        if not _rv:

            return {"ok": False,

                    "reason": "no reversal — advice, not an order"}

        if not _mt:

            return {"ok": False,

                    "reason": "no metric — unmeasurable change"}

        from safe_state import read_json as _rjR, write_json as _wjR

        try:

            _d = _rjR(str(RULES_FILE), {}) or {}

        except Exception:  # noqa: BLE001

            _d = {}

        _rules = _d.get("rules", []) if isinstance(_d, dict) else []

        _row = {"id": f"{_o}-{len(_rules) + 1}", "office": _o,

                "change": _ch, "reversal": _rv, "metric": _mt,

                "status": "proposed", "date": _today()}

        _rules.append(_row)

        try:

            RULES_FILE.parent.mkdir(parents=True, exist_ok=True)

        except Exception:  # noqa: BLE001

            pass

        _wjR(str(RULES_FILE), {"rules": _rules[-100:]})

        return {"ok": True, "row": _row}

    except Exception as _e:  # noqa: BLE001

        return {"ok": False, "reason": str(_e)[:120]}





def revert_rule(rule_id: str, reason: str, actor: str = "fixer") -> dict:

    """One-click revert: flips a live rule back, logs why. The Fixer

    calls this when a rule degrades its metric 2 runs straight — no

    meeting. Manual owners pass actor="owner". Never raises."""

    try:

        from safe_state import read_json as _rjV, write_json as _wjV

        try:

            _d = _rjV(str(RULES_FILE), {}) or {}

        except Exception:  # noqa: BLE001

            _d = {}

        _rules = _d.get("rules", []) if isinstance(_d, dict) else []

        for _r in _rules:

            try:

                if str(_r.get("id", "")) == str(rule_id):

                    _r["status"] = "reverted"

                    _r["reverted_by"] = str(actor or "fixer")[:40]

                    _r["revert_reason"] = str(reason or "")[:200]

                    _r["reverted_at"] = _today()

                    _wjV(str(RULES_FILE), {"rules": _rules[-100:]})

                    try:

                        log_room("fixer",

                                 f"reverted {_r.get('id')}: "

                                 f"{str(reason)[:80]}")

                    except Exception:  # noqa: BLE001

                        pass

                    return {"ok": True, "row": _r}

            except Exception:  # noqa: BLE001

                continue

        return {"ok": False, "reason": f"unknown rule '{rule_id}'"}

    except Exception as _e:  # noqa: BLE001

        return {"ok": False, "reason": str(_e)[:120]}



# Fresh-research shelf: one authoritative read per employee, refilled

# from real published sources (same shelf the locked verdict cites).

RESEARCH_SHELF = {

    "scout": [("https://developers.google.com/youtube/v3/docs/search/list",

               "relevance-ordered demand + view velocity before picking")],

    "script": [("https://www.nngroup.com/articles/empty-state-interface-design/",

                "empty states carry status+cues+pathways")],

    "voice": [("https://learn.microsoft.com/en-us/azure/cognitive-services/speech-service/speech-synthesis-markup-pronunciation",

               "SSML say-as: currency/numbers spoken explicitly")],

    "clips": [("https://www.nngroup.com/articles/empty-state-interface-design/",

               "match visuals to words before paying bandwidth")],

    "render": [("https://www.nngroup.com/articles/animation-usability/",

                "motion brief/precise or nothing")],

    "sound": [("https://developer.apple.com/design/human-interface-guidelines/motion",

               "feedback motion realistic, cancellable")],

    "merge": [("https://www.nngroup.com/articles/error-message-guidelines",

               "verify honestly, report plainly")],

    "upload": [("https://www.nngroup.com/articles/top-10-application-design-mistakes",

               "defaults, feedback, no junk drawers")],

    "qa": [("https://www.microsoft.com/en-us/research/blog/guidelines-for-human-ai-interaction-design",

            "HAX: capabilities, limits, correction, feedback")],

    "foreman": [("https://www.nngroup.com/articles/progressive-disclosure/",

                 "right detail, right hands, right time")],

    "fixer": [("https://www.nngroup.com/articles/error-message-guidelines",

               "audit honestly, reset only with permission, report back")],

}





def _today():

    try:

        return _dt.date.today().isoformat()

    except Exception:  # noqa: BLE001

        return "unknown-date"





def _now():

    try:

        return _dt.datetime.now().strftime("%H:%M:%S")

    except Exception:  # noqa: BLE001

        return "??:??:??"





def log_room(room: str, event: str) -> None:

    """Timestamped room log, atomic across processes. Never raises."""

    try:

        from safe_state import append_jsonl as _appendR

        _appendR(str(ROOMS_LOG), {"t": _now(), "date": _today(),

                                  "room": room, "event": event})

    except Exception as _e:  # noqa: BLE001

        # Audit trail itself failing is audit-relevant: stdout is the last

        # resort that cannot itself fail this way (no recursion: print never

        # calls log_room).

        print(f"WARNING: room log unwritten [{room}]: {_e}")





def run_table(topic: str = "", directive: str = "") -> dict:

    """Meeting Table ritual: roll call → KPI report → QA review slot →

    collective vs QA (65% rule) → actionables. Returns the ruling.

    Never raises."""

    try:

        from studio_agents import build_crew, debate

        log_room("table", f"convened: {directive or topic}"[:120])

        _crew, _bus = build_crew(run_exams=False)

        _bus.send("Foreman", "all", "table",

                  f"sitting down: {directive or topic}"[:120])

        _ctx = {"topic": topic, "directive": directive or topic,

                # Plan-only table: no draft exists at debate time, so Script

                # judges demand, not ink. Without this flag Script auto-votes

                # FIX ("nothing to judge") and the table burns a rebuttal

                # round overriding it 89% anyway — theater, not judgment.

                "plan_only": True}

        _d = debate(_crew, _ctx, topic=f"table: {topic}")

        # The table's own read rides into the ruling, so a plan meeting can
        # never be filed as a ship approval. (run_table meets with a topic
        # string: there is no draft to read at that hour.)
        _ruling = decide_qa_battle(_d.get("votes", {}),
                                   read=_d.get("read"))

        _bus.send("Foreman", "all", "ruling", _ruling["ruling"][:200])

        log_room("table", f"ruling: {_ruling['ruling']}"[:160])

        print(f"\nTABLE RULING: {_ruling['ruling']}\n")

        return _ruling

    except Exception as e:  # noqa: BLE001

        return {"ruling": f"table failed honestly ({e})",

                "winner": "none", "actionables": []}





SAFETY_VETO = {"scam", "fraud", "fake cure", "medical claim",

               "guaranteed income", "no risk", "cant lose",

               "doctor approved"}





def text_sim(a: str, b: str) -> float:

    """Trigram cosine similarity 0-1 (embedding gate without a

    model: near-identical reasons bundle, distinct ones stand).

    Pure, never raises."""

    try:

        import re as _reS

        _t = lambda s: {s[i:i + 3] for s in

                       _reS.findall(r"[a-z]+", (s or "").lower())

                       for i in range(max(0, len(s) - 2))}

        _a, _b = _t(a), _t(b)

        if not _a or not _b:

            return 0.0

        return round(len(_a & _b) / max(1, len(_a | _b)), 3)

    except Exception:  # noqa: BLE001

        return 0.0





def _read_why(read) -> str:
    """The table's own sentence about what it read, short enough to ride in a
    ruling line. Never raises."""
    try:
        return str((read or {}).get("why") or "the draft was read")[:90]
    except Exception:  # noqa: BLE001
        return "the draft was read"


def decide_qa_battle(votes: dict, read: dict = None) -> dict:

    """QA review battle, 65% rule: if QA says FIX but ≥65% of the other

    COUNTED hands say SHIP, the collective-super-power wins and its

    actionables execute; below that, QA's hold stands. Abstentions

    (uncertified, absent, crashed) count for nobody; under 5 counted

    hands there is no quorum and the table reconvenes. Two absolutes

    ride above the math: unanimous veto PARKS (nothing to fix toward),

    and a QA SAFETY veto (scam/fraud/medical/guaranteed-harm claims)

    holds against any majority and lands in the un-overridable veto

    log. Returns {'winner', 'ruling', 'actionables'}. Never raises."""

    try:

        _ql = ["scout", "script", "voice", "clips", "render", "sound",

               "merge", "upload", "foreman"]

        _others = [n for n in _ql

                   if (votes.get(n) or {}).get("ship") is not None

                   and n in votes]

        _ships = sum(1 for n in _others

                     if (votes.get(n) or {}).get("ship") is True)

        if len(_others) < 5:

            return {"winner": "none", "pct": 0,

                    "ruling": f"NO QUORUM ({len(_others)}/9 counted) — "

                              f"table reconvenes",

                    "actionables": []}

        _qa = (votes.get("qa") or {})

        _qa_fix = (votes.get("qa") or {}).get("ship") is False

        _pct = round(100 * _ships / len(_others)) if _others else 0

        # Absolute 1: unanimous veto PARKS. No majority to count, no

        # fix to aim at -- the table's answer is park, loudly.

        try:

            _counted = [_n for _n in _ql

                        if (votes.get(_n) or {}).get("ship") is not None

                        and _n in votes]

            _all_no = bool(_counted) and all(

                (votes.get(_n) or {}).get("ship") is False

                for _n in _counted) and _qa_fix

        except Exception:  # noqa: BLE001

            _all_no = False

        if _all_no:

            try:

                from safe_state import append_jsonl as _ajV

                _ajV(str(BASE / "output" / ".veto_log.jsonl"),

                     {"at": _today(), "kind": "unanimous",

                      "ruling": "PARK"}, bound=500)

            except Exception:  # noqa: BLE001

                pass

            return {"winner": "park", "pct": 0,

                    "ruling": "UNANIMOUS VETO — PARK. Nobody ships what "

                              "every hand rejects.",

                    "actionables": []}

        # Absolute 2: QA safety veto (harm-class claims) holds against

        # ANY majority and is logged un-overridably. The 65% law rules

        # taste and craft; safety is not a vote.

        if _qa_fix:

            try:

                _qr = str(_qa.get("reason", "")).lower()

                if any(_k in _qr for _k in SAFETY_VETO):

                    try:

                        from safe_state import append_jsonl as _ajV2

                        _ajV2(str(BASE / "output" / ".veto_log.jsonl"),

                             {"at": _today(), "kind": "safety",

                              "reason": _qr[:160]}, bound=500)

                    except Exception:  # noqa: BLE001

                        pass

                    return {"winner": "qa-safety", "pct": _pct,

                            "ruling": f"QA SAFETY VETO — PARK, no override "

                                      f"({_pct}% cannot outvote safety).",

                            "actionables": []}

            except Exception:  # noqa: BLE001

                pass

        if _qa_fix and _pct >= 65:

            _acts = [f"{n}: {(votes[n].get('reason') or '')[:80]}"

                     for n in _others if (votes.get(n) or {}).get("ship")]

            return {"winner": "collective", "pct": _pct,

                    "ruling": f"COLLECTIVE WINS {_pct}% vs QA — executing "

                              f"{len(_acts)} actionables",

                    "actionables": _acts}

        if _qa_fix:

            return {"winner": "qa", "pct": _pct,

                    "ruling": f"QA HOLDS ({_pct}% < 65%) — "

                              f"{_qa.get('reason', '')[:120]}",

                    "actionables": [f"qa: {_qa.get('reason', '')[:120]}"]}

        # QA signed — but a non-QA veto must never vanish into a fake

        # "unanimous". Ship by majority, objections logged as follow-ups.

        _obj = [f"{n}: {(votes.get(n) or {}).get('reason', '')[:80]}"

                for n in _others

                if not (votes.get(n) or {}).get("ship", True)]

        if _obj:

            return {"winner": "majority", "pct": _pct,

                    "ruling": f"SHIP {_pct}% with objections logged — "

                              f"{'; '.join(_obj)[:140]}",

                    "actionables": ["produce"] + _obj}

        _n_abs = sum(1 for n in _ql

                     if (votes.get(n) or {}).get("ship") is None)

        if _n_abs:

            return {"winner": "majority", "pct": _pct,

                    "ruling": f"SHIP {_pct}% ({_n_abs} abstained) — produce",

                    "actionables": ["produce"],

                    "dissent": [f"{n} abstained" for n in _ql

                                if (votes.get(n) or {}).get("ship") is None]}

        # R-1 dissent-or-account: a unanimous SHIP with zero objections and
        # zero abstentions is a rubber stamp until proven otherwise.
        #
        # What the law may NOT do is cost the channel a video. It used to
        # return winner="hold", and both consumers read that as "do not
        # produce": studio_agents.debate ships only on collective/unanimous/
        # majority, and the working day below `continue`d past the slot
        # without ever rolling cameras. So the one video every hand approved
        # was the one video the machine refused to make -- while the same
        # debate() had already printed "Verdict: SHIP - unanimous" to the
        # owner's screen. Measured 2026-12-16 on the shift that shipped
        # nothing off a table that voted SHIP ten-nil.
        #
        # The teeth stay, aimed at the table instead of the channel: the
        # receipt is filed (score_day charges the crew for it), the ruling
        # names the stamp out loud, and the next table owes a named risk.
        #
        # What was missing until 2026-12-18 was the thing that makes the word
        # "unanimous" mean anything: an eye on the draft. Measured on the live
        # ledger -- 302 unanimous-SHIP receipts, none of them from a meeting
        # that had read a line, because the planning table meets with a topic
        # STRING and nothing else. So the charge was being paid for weather and
        # a real stamp was indistinguishable from a plan meeting. `read` says
        # which meeting this was. A caller that says nothing (read=None) keeps
        # the old law, so no path gets weaker by accident.
        _saw = bool(isinstance(read, dict) and read.get("read"))
        _had_draft = bool(isinstance(read, dict)
                          and read.get("draft") in ("script", "final"))
        _rigor = "signed" if _saw else (
            "rubber-stamp" if _had_draft else (
                "plan" if isinstance(read, dict) else "rubber-stamp"))
        try:
            if _rigor == "signed":
                from failreceipt import emit_note as _emitR2
                _emitR2("table",
                        f"unanimous SHIP signed after a read "
                        f"({str((read or {}).get('lane') or 'a brain')[:30]})",
                        "no charge - the table read what it signed",
                        -1.0, str((read or {}).get("why", ""))[:120])
            elif _rigor == "plan":
                from failreceipt import emit_note as _emitR4
                _emitR4("table",
                        "plan vote: no draft in front of the table",
                        "planning, not a ship approval", -1.0,
                        str((read or {}).get("why", ""))[:120])
            elif _had_draft:
                from failreceipt import emit as _emitR3
                _emitR3("table", "ship signed with no eye on the draft",
                        "the critic was reachable and was not asked; this "
                        "ruling still produces, and the next table reads "
                        "before it signs", -1.0,
                        str((read or {}).get("why", ""))[:120])
            else:
                from failreceipt import emit as _emitR1
                _emitR1("table", "unanimous SHIP with no dissent row",
                        "SHIP with a rubber stamp on the record - the next "
                        "table owes a named risk", -1.0, "")
        except Exception:  # noqa: BLE001
            pass
        return {"winner": "unanimous", "pct": _pct, "ship": True,
                "rigor": _rigor,
                "read": _saw,
                "ruling": (
                    "SHIP - every hand agreed and the draft was read "
                    f"({_read_why(read)}). Signed, no stamp."
                    if _rigor == "signed" else (
                        "PLAN - every hand agreed with nothing in front of "
                        "them. This is a plan ruling, not a ship approval; "
                        "the doors downstream carry the judgment."
                        if _rigor == "plan" else
                        "SHIP - every hand agreed, and that unanimity is "
                        "filed as a rubber stamp (R-1). Produce; sign "
                        "nothing next time you cannot name a risk in.")),
                "actionables": ["produce",
                                "next table: name one risk before signing"],
                "dissent": []}

    except Exception:  # noqa: BLE001

        return {"winner": "none", "ruling": "battle abstained",

                "actionables": []}





def _load_kpi() -> dict:

    try:

        if KPI_FILE.exists():

            return _json.loads(KPI_FILE.read_text(encoding="utf-8")) or {}

    except Exception:  # noqa: BLE001

        pass

    return {}





def _save_kpi(data: dict) -> None:

    try:

        from safe_state import write_json as _wj

        _wj(str(KPI_FILE), data)

    except Exception:  # noqa: BLE001

        pass





def score_day() -> dict:

    """Daily KPI, company law (R-1): retention 30% + healthy 30% +

    workaholic 30% + fixer 10%. Retention is the headline: the

    channel's average kept-% across uploads with views (zero quota,

    read from the outcomes join file). No measured rows yet scores a

    neutral 50 -- absence of data is not failure. healthy = exam

    certification. workaholic = output volume today. fixer = Fixer's

    learning-curve audit. JARVIS acts on the scores (see jarvis_act).

    Never raises."""

    _out = {}

    try:

        # R-1 headline: channel retention, same for every hand (it is a

        # company number, not an individual one). Cached outcomes file,

        # no API, no quota. V-8: no-data scores 0 (absence IS failure

        # for the headline -- a channel with nothing measured headlines

        # nothing). Changed from neutral-50 by explicit order.

        _ret, _ret_n = 0, 0

        try:

            import json as _jsR

            _rows = []

            _of = BASE / "output" / ".forge" / "outcomes.jsonl"

            if _of.exists():

                for _ln in _of.read_text(encoding="utf-8").splitlines():

                    try:

                        _rows.append(_jsR.loads(_ln))

                    except Exception:  # noqa: BLE001

                        continue

            _vals = [float(_r.get("retention_pct", 0) or 0)

                     for _r in _rows

                     if int(_r.get("views", 0) or 0) > 0]

            if _vals:

                _ret = round(sum(_vals) / len(_vals), 1)

                _ret_n = len(_vals)

        except Exception:  # noqa: BLE001

            pass

        from studio_agents import build_crew, examine, load_lessons, read_talk

        _crew, _ = build_crew()

        _exam = examine(_crew)

        try:

            _mem = load_lessons(500)

        except Exception:  # noqa: BLE001

            _mem = []

        _today_s = _today()

        _filed = {}

        for _e in _mem:

            if str(_e.get("time", "")) == _today_s:

                # Receipt law: only graded lessons count (row-linked or

                # artifact-bearing). Bare exhaust ("shipped X clean",

                # "stumbled Nx") files but scores zero — filing volume

                # is not learning, and counting it farmed spam.

                try:

                    if not (_e.get("artifact") or _e.get("row") or

                            str(_e.get("grade", "")) == "receipted"):

                        continue

                except Exception:  # noqa: BLE001

                    continue

                _a = str(_e.get("agent", "")).lower()

                _filed[_a] = _filed.get(_a, 0) + 1

        try:

            _talk = read_talk(500)

        except Exception:  # noqa: BLE001

            _talk = []

        _said: dict = {}

        for _m in _talk:

            try:

                # Whispers (drills) don't count — attendance isn't work.

                if str(_m.get("kind", "")) == "whisper":

                    continue

                if str(_m.get("t", "")):

                    _n = str(_m.get("from", "")).lower()

                    _said[_n] = _said.get(_n, 0) + 1

            except Exception:  # noqa: BLE001

                pass

        _renders = 0

        try:

            _midnight = _dt.datetime.now().replace(hour=0, minute=0,

                                                   second=0, microsecond=0)

            for _p in (BASE / "output").glob("*_final.mp4"):

                try:

                    if _dt.datetime.fromtimestamp(

                            _p.stat().st_mtime) >= _midnight:

                        _renders += 1

                except Exception:  # noqa: BLE001

                    pass

        except Exception:  # noqa: BLE001

            pass

        _fix = {}

        try:

            _fx = _crew.get("fixer")

            _audit = _fx.audit_learning() if _fx else {}

            for _n in ("scout", "script", "voice", "clips", "render",

                         "sound", "merge", "upload", "qa", "foreman",

                         "fixer"):

                _fix[_n] = (100 if (_audit.get(_n, {}) or {}).get(

                    "verdict") == "learning" else 30)

        except Exception:  # noqa: BLE001

            pass

        for _name in ("scout", "script", "voice", "clips", "render",

                      "sound", "merge", "upload", "qa", "foreman",

                      "fixer"):

            _ex = _exam.get(_name, {})

            try:

                _a, _b = _ex.get("score", "0/0").split("/")

                _healthy = round(100 * int(_a) / max(1, int(_b)))

            except Exception:  # noqa: BLE001

                _healthy = 0

            # Y-2 work = results, not renders. Ships today (ledger) +

            # converting ships (7d uploads with views) + parks avoided

            # (gate PASS files today). 14 renders of cats = 14 renders,

            # not 100 work.

            try:

                _ships_today, _conv, _pass = 0, 0, 0

                import datetime as _dtY

                from main import load_uploads as _luY

                _today_d = _dtY.date.today()

                _week = (_today_d - _dtY.timedelta(days=7)).isoformat()

                for _u in _luY() or []:

                    try:

                        _ud = str(_u.get("time", ""))[:10]

                        if _ud == _today_s:

                            _ships_today += 1

                        if _ud >= _week and int(

                                _u.get("views", 0) or 0) > 0:

                            _conv += 1

                    except Exception:  # noqa: BLE001

                        continue

                try:

                    import glob as _gbY

                    for _gf in _gbY.glob(str(

                            BASE / "output" / ".forge" / "gate-*.json")):

                        try:

                            import json as _jsY

                            import datetime as _dtY2

                            _gd = _jsY.loads(open(

                                _gf, encoding="utf-8").read()) or {}

                            _mt = _dtY2.datetime.fromtimestamp(

                                __import__("os").path.getmtime(

                                    str(_gf))).date().isoformat()

                            if _mt == _today_s and str(

                                    _gd.get("verdict", "")) == "PASS":

                                _pass += 1

                        except Exception:  # noqa: BLE001

                            continue

                except Exception:  # noqa: BLE001

                    pass

                _work = min(100, 25 * min(_ships_today, 2) +

                            10 * min(_conv, 3) + 5 * min(_pass, 4))

            except Exception:  # noqa: BLE001

                _work = 0

            _fxs = _fix.get(_name, 50)

            _total = round(0.3 * _healthy + 0.3 * _work + 0.3 * _ret

                           + 0.1 * _fxs)

            # Y-1 curve + caps: lessons 0 caps at 60 (nothing filed,

            # nothing learned); retention <50 caps at 60 (the headline

            # is the ceiling). Identical scores get investigated via

            # the flat-curve receipt below, not celebrated.

            _caps = []

            if int(_filed.get(_name, 0) or 0) <= 0:

                _total = min(_total, 60)

                _caps.append("no-lessons")

            if _ret < 50:

                _total = min(_total, 60)

                _caps.append("retention<50")

            # Diverge-or-merge: components spread >= 60 means the total

            # is a lie by averaging — flag it, keep components separate.

            # Weights never auto-tune (tuning waits for post-10/07 order).

            _spread = max(_healthy, _work, _ret, _fxs) - min(

                _healthy, _work, _ret, _fxs)

            _out[_name] = {"healthy": _healthy, "work": _work,

                            "fixer": _fxs, "total": _total,

                            "diverged": bool(_spread >= 60),

                            "caps": _caps,

                            "ships_today": _ships_today,

                            "converting": _conv, "gate_pass": _pass,

                            "retention": _ret, "retention_n": _ret_n,

                            "exam": _ex.get("score", "?"),

                            "lessons_today": _filed.get(_name, 0),

                            "renders_today": _renders}

        _all = _load_kpi()

        _all[_today_s] = _out

        _save_kpi(_all)

        # Y-1 flat curve: top-3 spread <15 means grades can't differ,

        # so grades can't inform. Investigate, don't celebrate.

        try:

            _totals = sorted((_v.get("total", 0) for _v in _out.values()),

                             reverse=True)[:3]

            if len(_totals) == 3 and (_totals[0] - _totals[2]) < 15:

                from failreceipt import emit_note as _emitY

                _emitY("kpi", f"flat curve: top-3 spread "

                              f"{_totals[0] - _totals[2]}pts "

                              f"({_totals[0]}/{_totals[1]}/{_totals[2]})",

                       "investigate, not celebrate", -1.0, "")

        except Exception:  # noqa: BLE001

            pass

        log_room("clubhouse", "kpi scored for " + _today_s)

        try:

            jarvis_act(_out)

        except Exception:  # noqa: BLE001

            pass

    except Exception:  # noqa: BLE001

        pass

    return _out





def jarvis_act(scores: dict) -> list:

    """JARVIS acts on KPI for the company's benefit: bottom scorer gets

    a study order, perfect hands get clubhouse praise, stale hands get

    Fixer referrals. Actions logged + persisted. Never raises."""

    _acts = []

    try:

        if not scores:

            return _acts

        _rank = sorted(scores.items(), key=lambda kv: -kv[1].get("total", 0))

        _bottom, _bs = _rank[-1]

        if _bs.get("total", 100) < 50:

            _acts.append(f"study order: {_bottom} re-sits exams + reads "

                         f"its curriculum (total {_bs.get('total')})")

        for _n, _s in _rank[:3]:

            if _s.get("total", 0) >= 85:

                _acts.append(f"praise: {_n} holds {_s.get('total')} — "

                             f"clubhouse material")

        try:

            from studio_agents import build_crew as _bc

            _c, _ = _bc()

            _fx = _c.get("fixer")

            _audit = _fx.audit_learning() if _fx else {}

            for _n, _c2 in _audit.items():

                if (_c2.get("verdict") == "stale"

                        and _n in [k for k, _ in _rank[-2:]]):

                    _acts.append(f"fixer referral: {_n} shows no applied "

                                 f"learning — audit deep, reset if idle")

        except Exception:  # noqa: BLE001

            pass

        if _acts:

            log_room("clubhouse", "JARVIS acts: " + "; ".join(_acts)[:200])

            try:

                with open(BASE / "output" / ".jarvis_actions.jsonl", "a",

                          encoding="utf-8") as _f:

                    _f.write(_json.dumps({"date": _today(),

                                          "actions": _acts}) + "\n")

            except Exception as _e:  # noqa: BLE001

                # Decided actions not persisted = next run forgets. Loud so

                # the actions below aren't mistaken for recorded ones.

                print(f"WARNING: JARVIS actions unrecorded ({_e}) — "

                      f"treated as announced-only.")

            print("\nJARVIS ACTS:")

            for _x in _acts:

                print(f"   - {_x}")

    except Exception:  # noqa: BLE001

        pass

    return _acts





def reap_rooms(max_age_d: int = 90) -> int:

    """Compact the rooms log: drop entries older than max_age_d days.

    The rooms log is narration, not ledger -- old rooms rot. Returns

    rows dropped. Never raises."""

    try:

        import json as _jsR

        import time as _tR

        from datetime import datetime as _dtR

        _p = BASE / "output" / ".rooms.jsonl"

        if not _p.exists():

            return 0

        _cut = _tR.time() - max_age_d * 86400

        _kept, _drop = [], 0

        for _ln in _p.read_text(encoding="utf-8",

                                errors="replace").splitlines():

            if not _ln.strip():

                continue

            try:

                _e = _jsR.loads(_ln)

                _t = str(_e.get("t", ""))

                try:

                    _ts = _dtR.fromisoformat(_t).timestamp()

                except Exception:  # noqa: BLE001

                    _ts = _tR.time()

                if _ts < _cut:

                    _drop += 1

                    continue

            except Exception:  # noqa: BLE001

                pass

            _kept.append(_ln)

        if _drop:

            _p.write_text("\n".join(_kept) + "\n", encoding="utf-8")

        return _drop

    except Exception:  # noqa: BLE001

        return 0





def clubhouse(day: str = "") -> dict:

    """Top-3 KPI assets of the day → clubhouse files. Never raises."""

    try:

        _day = day or _today()

        try:

            reap_rooms()

        except Exception:  # noqa: BLE001

            pass

        # N-1 empty-day gate: no renders AND no uploads today means no

        # ceremony. Yesterday's board stands; one quiet line, no seal,

        # no rewrite. Data (KPI) still records; celebration doesn't.

        try:

            _mid = _dt.datetime.now().replace(hour=0, minute=0, second=0,

                                              microsecond=0)

            _acted = False

            for _p in (BASE / "output").glob("*_final.mp4"):

                try:

                    if _dt.datetime.fromtimestamp(

                            _p.stat().st_mtime) >= _mid:

                        _acted = True

                        break

                except Exception:  # noqa: BLE001

                    continue

            if not _acted:

                try:

                    from main import load_uploads as _luN

                    for _e in _luN() or []:

                        if str(_e.get("time", ""))[:10] >= _day:

                            _acted = True

                            break

                except Exception:  # noqa: BLE001

                    pass

            if not _acted:

                print(f"Clubhouse: quiet day ({_day}) -- board stands, "

                      f"no ceremony on nothing.")

                _old = _load_kpi().get(_day, {})

                _t3 = []

                try:

                    _t3 = _json.loads(CLUB_JSON.read_text(

                        encoding="utf-8")).get("top3", [])

                except Exception:  # noqa: BLE001

                    pass

                return {"date": _day, "top3": _t3, "quiet": True}

        except Exception:  # noqa: BLE001

            pass

        _all = _load_kpi()

        _d = _all.get(_day) or score_day()

        _rank = sorted(_d.items(), key=lambda kv: -kv[1].get("total", 0))

        _top3 = [(n, s.get("total", 0)) for n, s in _rank[:3]]

        _txt = (f"JOJO LEADERBOARD CLUBHOUSE — {_day}\n"

                f"Law: retention 30% + healthy 30% + workaholic 30% + "

                f"fixer 10%.\n" +

                "\n".join(f"{i + 1}. {n} — {s} "

                           f"(retention {(_d[n].get('retention'))}, "

                           f"healthy {(_d[n].get('healthy'))}, "

                           f"work {(_d[n].get('work'))}, "

                           f"fixer {(_d[n].get('fixer'))})"

                           for i, (n, s) in enumerate(_top3)) +

                "\nTop 3 earned tomorrow by today's effort.\n")

        # Standing quota scoreboard: today's uploads' average hold, from

        # the cached outcomes join (no API). Moves daily or explains why.

        try:

            import json as _jsW

            _ups = _jsW.loads((BASE / "output" / ".uploads.json")

                              .read_text(encoding="utf-8")) or []

            _tids = {str(_e.get("id", "")) for _e in _ups

                     if str(_e.get("time", ""))[:10] == _day

                     and _e.get("id")}

            _holds = []

            _of = BASE / "output" / ".forge" / "outcomes.jsonl"

            if _of.exists() and _tids:

                for _ln in _of.read_text(encoding="utf-8").splitlines():

                    try:

                        _r = _jsW.loads(_ln)

                    except Exception:  # noqa: BLE001

                        continue

                    if str(_r.get("video_id", "")) in _tids and int(

                            _r.get("views", 0) or 0) > 0:

                        _holds.append(float(_r.get("retention_pct", 0)

                                            or 0))

            if _holds:

                _txt += (f"Workday hold: "

                         f"{round(sum(_holds) / len(_holds), 1)}% kept "

                         f"across {len(_holds)} of today's uploads.\n")

            else:

                _txt += ("Workday hold: no measured uploads today yet "

                         "(views lag 24-72h).\n")

        except Exception:  # noqa: BLE001

            pass

        CLUB_TXT.parent.mkdir(parents=True, exist_ok=True)

        CLUB_TXT.write_text(_txt, encoding="utf-8")

        CLUB_JSON.write_text(_json.dumps({"date": _day, "top3": _top3,

                                          "all": _d}, indent=1),

                             encoding="utf-8")

        log_room("clubhouse", "top3: " + ", ".join(n for n, _ in _top3))

        print("\n" + _txt)

        return {"date": _day, "top3": _top3}

    except Exception:  # noqa: BLE001

        return {"date": day, "top3": []}





def fetch_research(agent: str, max_chars: int = 2000) -> str:

    """One fresh brief for one employee, cached per day. Real download,

    naive extract, capped — with a quality gate: JS-walled, empty or

    boilerplate-only pages are rejected and yesterday's good brief

    carries forward instead of caching garbage as knowledge.

    Never raises."""

    try:

        RESEARCH_DIR.mkdir(parents=True, exist_ok=True)

        _dest = RESEARCH_DIR / f"{_today()}_{agent}.txt"

        if _dest.exists() and _dest.stat().st_size > 200:

            return _dest.read_text(encoding="utf-8", errors="replace")

        import re as _re2

        import datetime as _dt2



        def _good(text: str) -> bool:

            _t = str(text or "")

            if len(_t) < 500:

                return False

            for _bad in ("requires JavaScript", "enable JavaScript",

                         "403 Forbidden", "Access Denied", "404 Not Found",

                         "needs authorization", "signing in or changing"):

                if _bad.lower() in _t.lower():

                    return False

            return True



        def _carry_forward() -> str:

            try:

                for _back in range(1, 8):

                    _day = (_dt2.date.today() -

                            _dt2.timedelta(days=_back)).isoformat()

                    _old = RESEARCH_DIR / f"{_day}_{agent}.txt"

                    if _old.exists():

                        _txt = _old.read_text(encoding="utf-8",

                                              errors="replace")

                        if _good(_txt.split("Focus:", 1)[-1]

                                 if "Focus:" in _txt else _txt):

                            return _txt

            except Exception:  # noqa: BLE001

                pass

            return ""



        import requests as _rq

        # Quota guard: study never burns network/quota while frozen.

        try:

            import json as _jsQ

            _qp = BASE / "output" / ".quota_freeze.json"

            if _qp.exists():

                _qz = _jsQ.loads(_qp.read_text(encoding="utf-8")) or {}

                import time as _tQ

                if _qz.get("frozen") and float(_qz.get("until", 0)) > _tQ.time():

                    return _carry_forward()

        except Exception:  # noqa: BLE001

            pass

        _shelf = RESEARCH_SHELF.get(agent, [])

        if not _shelf:

            return _carry_forward()

        _url, _hint = _shelf[0]

        _r = _rq.get(_url, timeout=25, headers={"User-Agent": "JOJO/1.0"})

        _r.raise_for_status()

        import re as _re

        _t = _re.sub(r"<script.*?</script>", " ",

                     _r.text, flags=_re.S | _re.I)

        _t = _re.sub(r"<style.*?</style>", " ", _t,

                     flags=_re.S | _re.I)

        _t = _re.sub(r"<[^>]+>", " ", _t)

        _t = _re.sub(r"\s+", " ", _t).strip()[:max_chars]

        if not _good(_t):

            return _carry_forward()

        _brief = f"Source: {_url}\nFocus: {_hint}\n\n{_t}"

        # Q-3: external web bytes quarantined at the write source —

        # research files stay strict UTF-8, bad bytes visible as [?xx].

        try:

            from safe_state import quarantine_text as _qtR

            _brief = _qtR(_brief)

        except Exception:  # noqa: BLE001

            pass

        _dest.write_text(_brief, encoding="utf-8", errors="replace")

        return _brief

    except Exception:  # noqa: BLE001

        return ""





def study_pack() -> dict:

    """Daily curriculum per employee: academy lessons + fresh research

    brief, written to output/.curriculum_<date>.json. Stored for exam

    rooms. Research files older than RESEARCH_TTL_D (30d) are pruned

    first (stale reading rots the crew). Single-flight (W-1): cross-

    process mkdir lock — a second caller WAITS up to 120s, then reuses

    today's curriculum instead of piling an 11-fetch pileup. Stale

    (>15min) or dead-pid locks are reclaimed. Z-2: briefs carry

    applied:yes/no — a brief whose focus never reaches a lesson within

    7d is shelf decor and gets pruned (stale cache = rumor). Never

    raises."""

    RESEARCH_TTL_D = 30

    import time as _tS

    # Z-2 applied check first: brief focus words reaching a lesson =

    # applied research (compounds); 7d unapplied = decor (pruned).

    try:

        from studio_agents import load_lessons as _llZ

        import datetime as _dtZ

        import re as _reZ

        _les_blob = " ".join(

            str(_e.get("lesson", "")) for _e in (_llZ(500) or [])).lower()

        _applied = {}

        try:

            import json as _jsZA

            _ap = BASE / "output" / ".research_applied.json"

            if _ap.exists():

                _applied = _jsZA.loads(_ap.read_text(

                    encoding="utf-8")) or {}

        except Exception:  # noqa: BLE001

            pass

        for _bf in RESEARCH_DIR.glob("*.txt"):

            try:

                _age_d = (_tS.time() - _bf.stat().st_mtime) / 86400

                _txt = _bf.read_text(encoding="utf-8",

                                     errors="replace")

                _focus = ""

                for _ln in _txt.splitlines():

                    if _ln.startswith("Focus:"):

                        _focus = _ln[6:].strip()

                        break

                _words = [_w for _w in _reZ.findall(

                    r"[a-z]{4,}", (_focus or "").lower())][:8]

                _hit = sum(1 for _w in _words if _w in _les_blob)

                if _hit >= 3:

                    _applied[_bf.name] = {"applied": True,

                                          "hits": _hit}

                elif _age_d > 7 and not (_applied.get(

                        _bf.name, {}) or {}).get("applied"):

                    _applied[_bf.name] = {"applied": False,

                                          "pruned": True}

                    try:

                        _bf.unlink()

                    except Exception:  # noqa: BLE001

                        pass

            except Exception:  # noqa: BLE001

                continue

        try:

            import json as _jsZA2

            from safe_state import write_json as _wjZA

            _wjZA(str(BASE / "output" / ".research_applied.json"),

                  _applied)

        except Exception:  # noqa: BLE001

            pass

    except Exception:  # noqa: BLE001

        pass

    _lockd = BASE / "output" / ".study_lock.d"

    _owner = False

    try:

        import os as _oS

        import json as _jS

        _deadline = _tS.time() + 120

        while True:

            try:

                _lockd.mkdir()

                (_lockd / "info.json").write_text(_jS.dumps(

                    {"pid": _oS.getpid(), "t": _tS.time()}),

                    encoding="utf-8")

                _owner = True

                break

            except FileExistsError:

                try:

                    _info = _jS.loads(

                        (_lockd / "info.json").read_text(

                            encoding="utf-8")) or {}

                    _pid = int(_info.get("pid", 0) or 0)

                    _age = _tS.time() - float(_info.get("t", 0) or 0)

                    _alive = False

                    try:

                        import subprocess as _spA

                        _r = _spA.run(

                            ["tasklist", "/FI", f"PID eq {_pid}"],

                            capture_output=True, text=True, timeout=10)

                        _alive = str(_pid) in (_r.stdout or "")

                    except Exception:  # noqa: BLE001

                        _alive = _age < 900

                    if (not _alive) or _age > 900:

                        import shutil as _shS

                        _shS.rmtree(str(_lockd), ignore_errors=True)

                        continue

                except Exception:  # noqa: BLE001

                    pass

                if _tS.time() >= _deadline:

                    break

                _tS.sleep(2)

        if not _owner:

            # Second caller waited 120s: reuse today's curriculum, never

            # pile. No curriculum yet = honest empty, not a pileup.

            try:

                _cd = BASE / "output" / f".curriculum_{_today()}.json"

                if _cd.exists():

                    return _jS.loads(_cd.read_text(encoding="utf-8")) or {}

            except Exception:  # noqa: BLE001

                pass

            return {"waiting": "study in flight elsewhere — reused/empty"}

    except Exception:  # noqa: BLE001

        _owner = False

    try:

        from studio_agents import ACADEMY

    except Exception:  # noqa: BLE001

        ACADEMY = {}

    _pack = {}

    try:

        import time as _tR

        _cut = _tR.time() - RESEARCH_TTL_D * 86400

        for _f in RESEARCH_DIR.glob("*.txt"):

            try:

                if _f.stat().st_mtime < _cut:

                    _f.unlink()

            except Exception:  # noqa: BLE001

                continue

    except Exception:  # noqa: BLE001

        pass

    try:

        for _a in ("scout", "script", "voice", "clips", "render",

                     "sound", "merge", "upload", "qa", "foreman",

                     "fixer"):

            _lessons = list((ACADEMY or {}).get(_a, []))

            _brief = fetch_research(_a)

            _pack[_a] = {"date": _today(), "lessons": _lessons,

                         "research_chars": len(_brief),

                         "research_file": (str(RESEARCH_DIR /

                                               f"{_today()}_{_a}.txt")

                                            if _brief else "")}

        _dest = BASE / "output" / f".curriculum_{_today()}.json"

        _dest.write_text(_json.dumps(_pack, indent=1), encoding="utf-8")

        log_room("study", f"curriculum fed for {_today()}")

        print(f"\nSTUDY PACK fed for {_today()}: "

              f"{sum(len(v['lessons']) for v in _pack.values())} lessons + "

              f"fresh briefs.\n")

    except Exception:  # noqa: BLE001

        pass

    # Release MY study lock; another study's lock is never touched.

    try:

        if _owner:

            import os as _oR

            import shutil as _shR

            _info = {}

            try:

                import json as _jR

                _info = _jR.loads(

                    (_lockd / "info.json").read_text(

                        encoding="utf-8")) or {}

            except Exception:  # noqa: BLE001

                pass

            if int(_info.get("pid", 0) or 0) == _oR.getpid():

                _shR.rmtree(str(_lockd), ignore_errors=True)

    except Exception:  # noqa: BLE001

        pass

    return _pack





WORKDAY_PLAN = [

    ("exams", "Morning exams — everyone proves they still deserve the job"),

    ("directive", "Fresh orders — Director studies the channel, decides"),

    ("study", "Study rooms — fresh research per employee"),

    ("brainstorm", "Mandatory brainstorm — crew debates the day plan"),

    ("table", "Meeting table — QA reviews, collective answers"),

    ("produce", "Producing — cameras roll, 4 videos back-to-back"),

    ("review", "Team review — QA watches each final like a viewer"),

    ("clubhouse", "Clubhouse — scores, top-3, JARVIS seals the day"),

]



# A real shift ships this many videos. Each gets a fresh directive, its

# own table ruling and its own QA review (inside run_with_crew), stamped

# at different times through the day.

WORKDAY_VIDEOS = 4





def workday_volume() -> int:

    """Viewer-verdict doctrine: 42-at-volume loses to 60-at-half-volume.

    Volume never outruns hold — when retention slips below baseline,

    volume drops first (4 -> 2), cadence serving retention, never the

    reverse. Twin law beside the FAIL-governor: flat FAILs + rising

    holds, or the factory shrinks until both. Never raises."""

    try:

        from analytics_engine import promotion_eligible as _pe

        _p = _pe() or {}

        _lift = float(_p.get("lift_pp", 0) or 0)

        _avg = float(_p.get("channel_avg", 0) or 0)

        # 55-at-half-volume (beside step 8): full volume needs holds

        # AND lift. avg<55 or lift<0 → 2. Cadence serves retention.

        if _lift < 0 or _avg < 55:

            try:

                from failreceipt import emit as _emitV

                _emitV("workday",

                       f"volume cut 4->2: avg {_avg}% / lift {_lift}pp",

                       "cadence serves retention", -1.0, "")

            except Exception:  # noqa: BLE001

                pass

            return 2

        return WORKDAY_VIDEOS

    except Exception:  # noqa: BLE001

        return WORKDAY_VIDEOS



WORKDAY_FILE = BASE / "output" / ".workday.json"





def _phase(name: str, state: str, detail: str = "") -> None:

    """Write live phase state (schedule watcher reads it) + announce it

    in JARVIS voice on the bus. Atomic across processes. Never raises."""

    try:

        from safe_state import modify_json as _modW



        def _set(_st):

            _st = _st if isinstance(_st, dict) else {}

            _st[name] = {"state": state, "detail": str(detail)[:200],

                         "t": _now()}

            _st["_updated"] = _now()

            return _st



        _modW(str(WORKDAY_FILE), {}, _set)

    except Exception:  # noqa: BLE001

        pass

    try:

        from studio_agents import Bus as _Bus2

        _Bus2().send("JARVIS", "all", "note",

                     f"{name}: {state}" + (f" — {detail}"[:160]

                                           if detail else ""))

    except Exception:  # noqa: BLE001

        pass





def slo_check() -> dict:

    """N-2 SLOs + freeze rule, read from ledgers (no API, no quota).

    SLO-1 ship: uploads / rendered finals (7d) >= 50%.

    SLO-2 gate noise: parks / (ships + parks) (7d) <= 40%.

    SLO-3 freshness: outcomes join + diet poll age <= 48h.

    Any breach twice running freezes experiments (rematch/hook-first

    slots go normal until green). State in output/.forge/slo.json.

    Never raises."""

    import json as _jsS

    _st = {"slos": {}, "breached": [], "frozen": False, "at": _today()}

    try:

        _now = _dt.datetime.now()

        _cut = _now - _dt.timedelta(days=7)

        _renders, _ships, _parks = 0, 0, 0

        try:

            for _p in (BASE / "output").glob("*_final.mp4"):

                try:

                    if _dt.datetime.fromtimestamp(

                            _p.stat().st_mtime) >= _cut:

                        _renders += 1

                except Exception:  # noqa: BLE001

                    continue

        except Exception:  # noqa: BLE001

            pass

        try:

            from main import load_uploads as _luS

            for _e in _luS() or []:

                try:

                    if _dt.datetime.fromisoformat(

                            str(_e.get("time", ""))) >= _cut:

                        _ships += 1

                except Exception:  # noqa: BLE001

                    continue

        except Exception:  # noqa: BLE001

            pass

        try:

            for _p in (BASE / "output" / ".parked").glob("*.json"):

                try:

                    if _dt.datetime.fromtimestamp(

                            _p.stat().st_mtime) >= _cut:

                        _parks += 1

                except Exception:  # noqa: BLE001

                    continue

        except Exception:  # noqa: BLE001

            pass

        _ship_rate = (_ships / max(1, _renders))

        _park_rate = (_parks / max(1, _ships + _parks))

        _st["slos"]["ship_rate"] = {"v": round(_ship_rate, 2),

                                    "bar": 0.5,

                                    "ok": _ship_rate >= 0.5}

        _st["slos"]["park_rate"] = {"v": round(_park_rate, 2),

                                    "bar": 0.4,

                                    "ok": _park_rate <= 0.4}

        _fresh_ok, _ages = True, {}

        _disk_gb = 999.0

        try:

            import shutil as _shD

            _disk_gb = _shD.disk_usage(str(BASE)).free / 1e9

            if _disk_gb < 5:

                _fresh_ok = False

        except Exception:  # noqa: BLE001

            pass

        for _fn, _key in (("output/.forge/outcomes.jsonl", "outcomes"),

                          ("output/.forge/diet_top10.json", "diet")):

            try:

                _p = BASE / _fn

                if _p.exists():

                    _age_h = (_now - _dt.datetime.fromtimestamp(

                        _p.stat().st_mtime)).total_seconds() / 3600

                    _ages[_key] = round(_age_h, 1)

                    if _age_h > 48:

                        _fresh_ok = False

                else:

                    _ages[_key] = None

                    _fresh_ok = False

            except Exception:  # noqa: BLE001

                _fresh_ok = False

        _st["slos"]["freshness"] = {"v": _ages, "bar": "48h",

                                    "ok": _fresh_ok}

        _st["slos"]["disk_gb"] = {"v": round(_disk_gb, 1), "bar": 5,

                                  "ok": _disk_gb >= 5}

        for _k, _v in _st["slos"].items():

            if not _v.get("ok"):

                _st["breached"].append(_k)

        _prev = {}

        try:

            _prev = _jsS.loads((BASE / "output" / ".forge" / "slo.json")

                               .read_text(encoding="utf-8")) or {}

        except Exception:  # noqa: BLE001

            pass

        _st["frozen"] = bool(_st["breached"]) and bool(

            (_prev.get("breached") or []))

        try:

            (BASE / "output" / ".forge").mkdir(parents=True,

                                              exist_ok=True)

            (BASE / "output" / ".forge" / "slo.json").write_text(

                _jsS.dumps(_st, indent=1), encoding="utf-8")

        except Exception:  # noqa: BLE001

            pass

    except Exception:  # noqa: BLE001

        pass

    return _st





def retention_slots() -> list:

    """Standing retention law (2 of 4 workday slots): unshipped rematches

    first (base title + niche + baseline), then hook-first demand-led

    diet topics. Returns [{topic, niche, kind, baseline}]. Never raises.

    Law bends (slots fall back to normal issue) but never breaks.

    Frozen by SLO breach (governor): experiments park until green."""

    out = []

    try:

        try:

            if slo_check().get("frozen", False):

                return out

        except Exception:  # noqa: BLE001

            pass

        import json as _jsR

        _rm = _jsR.loads((BASE / "output" / ".rematch.json")

                         .read_text(encoding="utf-8")) or {}

        _titles = [str(t) for t in (_rm.get("titles", []) or [])]

        _niches = _rm.get("niches", {}) or {}

        _base = (_rm.get("baseline", {}) or {})

        try:

            from main import load_youtube_titles as _lyt

            from content_gen import topic_twins as _twR

            _yt = _lyt()

        except Exception:  # noqa: BLE001

            _yt, _twR = [], None

        for _t in _titles:

            try:

                _n = 99

                if _twR is not None:

                    _n = sum(1 for _u in _yt

                             if _twR(_t, [_u]) or _twR(_u, [_t]))

                if _n < 2:

                    out.append({"topic": _t,

                                "niche": str(_niches.get(_t, "Business")),

                                "kind": "rematch",

                                "baseline": _base.get(_t)})

                    if len(out) >= 2:

                        return out

            except Exception:  # noqa: BLE001

                continue

        if len(out) < 2:

            try:

                _dp = _jsR.loads((BASE / "output" / ".forge" /

                                  "diet_top10.json").read_text(

                                      encoding="utf-8")) or {}

                for _niche, _rows in (_dp.get("rows", {}) or {}).items():

                    for _r in _rows or []:

                        try:

                            _co = str((_r.get("demand") or {}).get(

                                "cohort", ""))

                            _dt = str(_r.get("topic", ""))

                            if _co == "demand-led" and _dt:

                                _dup = False

                                if _twR is not None:

                                    _dup = any(

                                        _twR(_dt, [_u]) or _twR(_u, [_dt])

                                        for _u in _yt)

                                if not _dup and all(

                                        _dt != _o.get("topic")

                                        for _o in out):

                                    out.append(

                                        {"topic": _dt,

                                         "niche": str(_niche).title(),

                                         "kind": "hook-first",

                                         "baseline": None})

                                    if len(out) >= 2:

                                        return out

                        except Exception:  # noqa: BLE001

                            continue

            except Exception:  # noqa: BLE001

                pass

    except Exception:  # noqa: BLE001

        pass

    return out





def write_next4() -> dict:

    """HALF-1 slate: materialize the next-4 (retention 2+2) to

    output/.forge/next-4.json with quorum flags per slot. One step

    becomes four, on disk, checkable. Never raises."""

    import datetime as _dt4

    _out = {"at": _dt4.datetime.now().isoformat(timespec="seconds"),

            "slots": []}

    try:

        _have = list(retention_slots() or [])

        # Fill to four: diet demand-led rows join the rematch base.

        # One step becomes four, on disk.

        if len(_have) < 4:

            try:

                import json as _jsD

                from content_gen import topic_twins as _twD

                _dp = _jsD.loads((BASE / "output" / ".forge" /

                                   "diet_top10.json").read_text(

                                       encoding="utf-8")) or {}

                for _rows in (_dp.get("rows", {}) or {}).values():

                    for _r in _rows or []:

                        try:

                            if len(_have) >= 4:

                                break

                            _co = str((_r.get("demand") or {}).get(

                                "cohort", ""))

                            _dt = str((_r or {}).get("topic", ""))

                            if _co == "demand-led" and _dt and all(

                                    not _twD(_dt, [_o.get("topic", "")])

                                    for _o in _have if _o.get("topic")):

                                _have.append(

                                    {"topic": _dt, "niche": "Finance",

                                     "kind": "hook-first",

                                     "baseline": None})

                        except Exception:  # noqa: BLE001

                            continue

                        if len(_have) >= 4:

                            break

                    if len(_have) >= 4:

                        break

            except Exception:  # noqa: BLE001

                pass

        for _s in _have:

            _row = dict(_s)

            try:

                import sys as _sys4

                _sys4.path.insert(0, str(BASE))

                from director import fresh_quorum as _fq

                import json as _js4

                _fresh = False

                try:

                    _dd = _js4.loads((BASE / "output" / ".directive.json")

                                     .read_text(encoding="utf-8")) or {}

                    _fresh = bool(_dd.get("channel_fresh"))

                except Exception:  # noqa: BLE001

                    pass

                _q = _fq(_s.get("topic", ""), _s.get("niche", "Finance"),

                         {"fresh": _fresh}, {}) or {}

                _row["quorum"] = bool(_q.get("quoromed", False))

                _row["quorum_missing"] = [

                    k for k, v in _q.items() if v is False]

            except Exception:  # noqa: BLE001

                _row["quorum"] = False

                _row["quorum_missing"] = ["quorum-uncheckable"]

            _out["slots"].append(_row)

        from safe_state import write_json as _wj4

        _wj4(str(BASE / "output" / ".forge" / "next-4.json"), _out)

    except Exception:  # noqa: BLE001

        pass

    return _out





def start_workday(on_phase=None, stop_event=None) -> dict:

    """One button, whole day: roll call + exams → fresh directive →

    study pack → brainstorm → table → 4 videos (each: fresh orders,

    table ruling, produce, QA review) → team review → KPI +

    clubhouse. on_phase(name, state, detail) callback for live UI.

    stop_event halts between videos (a mid-video STOPPED_BY_USER aborts

    the run and is re-raised, never swallowed).

    JARVIS narrates every phase in plain words. Each phase room-logged;

    failures logged, never raised out (except user STOP).

    Returns {'phases': {...}, 'output': [paths], 'videos': [...]}.

    Never raises (except STOP)."""

    def _emit(name, state, detail=""):

        try:

            _phase(name, state, detail)

        except Exception:  # noqa: BLE001

            pass

        try:

            if on_phase is not None:

                on_phase(name, state, detail)

        except Exception:  # noqa: BLE001

            pass



    _phases: dict = {}

    _outs: list = []

    _vids: list = []

    try:

        from studio_agents import build_crew, examine, run_with_crew

        log_room("table", "WORKING DAY started")

        _emit("exams", "working", "JARVIS: morning exams — everyone proves it")

        # 1. Roll call + exams.

        try:

            _crew, _ = build_crew(run_exams=False)

            _ex = examine(_crew, fresh=True)

            _phases["exams"] = (

                f"{sum(1 for v in _ex.values() if v.get('pass'))}"

                f"/{len(_ex)} certified")

            _emit("exams", "done", f"JARVIS: {_phases['exams']}")

        except Exception as e:  # noqa: BLE001

            _phases["exams"] = f"failed honestly ({e})"

            _emit("exams", "failed", _phases["exams"])

        # 2. Fresh directive (mandatory updated data).

        _d = {}

        try:

            from director import issue as _issue

            _emit("directive", "working",

                  "JARVIS: Director studying the channel fresh")

            _d = _issue() or {}

            _phases["directive"] = (

                f"[{_d.get('niche')}] {_d.get('topic')}")

            _emit("directive", "done",

                  f"JARVIS orders: {_phases['directive']}")

        except Exception as e:  # noqa: BLE001

            _phases["directive"] = f"failed honestly ({e})"

            _emit("directive", "failed", _phases["directive"])

        # W-1: directive HOLD holds the whole day. Stale channel data +

        # a dead Google is not a morning to burn quota on — exams stand,

        # renders wait, nothing piles.

        if str((_d or {}).get("verdict", "")) == "HOLD":

            _phases["hold"] = ("HOLD: " +

                               str((_d or {}).get("demand_why", ""))[:120])

            _emit("directive", "done",

                  "JARVIS: HOLD day — renders wait for fresh data")

            log_room("table", "WORKING DAY held: " + _phases["hold"])

            return {"phases": _phases, "output": [], "videos": [],

                    "verdict": "HOLD"}

        # 3. Study pack for exam rooms.

        try:

            _emit("study", "working", "JARVIS: feeding study rooms")

            study_pack()

            _phases["study"] = "fed"

            _emit("study", "done", "JARVIS: study rooms fed")

        except Exception as e:  # noqa: BLE001

            _phases["study"] = f"failed honestly ({e})"

            _emit("study", "failed", _phases["study"])

        # 4. Brainstorm: crew debates the plan before the table.

        try:

            _emit("brainstorm", "working",

                  "JARVIS: mandatory brainstorm — crew debates the plan")

            from studio_agents import debate as _debate

            _crew2, _ = build_crew(run_exams=False)

            _bd = _debate(_crew2, {"topic": str((_d or {}).get("topic", "")),

                                   "directive": "brainstorm the day plan"},

                          topic="brainstorm")

            _phases["brainstorm"] = ("SHIP — plan holds" if _bd.get("ship")

                                     else "FIX — " + "; ".join(

                                         f"{n}: {w}" for n, w in

                                         _bd.get("vetoes", []))[:100])

            _emit("brainstorm", "done", f"JARVIS: {_phases['brainstorm']}")

        except Exception as e:  # noqa: BLE001

            _phases["brainstorm"] = f"failed honestly ({e})"

            _emit("brainstorm", "failed", _phases["brainstorm"])

        # 5. Table convenes on the directive.

        try:

            _emit("table", "working", "JARVIS: table convenes, QA reviews")

            _t = run_table(str((_d or {}).get("topic", "")),

                           "working-day table")

            _phases["table"] = str(_t.get("ruling", ""))[:120]

            _emit("table", "done", f"JARVIS ruling: {_phases['table']}")

        except Exception as e:  # noqa: BLE001

            _phases["table"] = f"failed honestly ({e})"

            _emit("table", "failed", _phases["table"])

        # 6. Produce: a real shift ships WORKDAY_VIDEOS videos back-to-back.

        # Each gets a fresh directive (video 1 reuses the day's), its own

        # table ruling, its own produce run and its own QA review — the

        # review lives inside run_with_crew (post debate + QA viewer

        # verdict), stamped at different times. Stops early after 2

        # straight failures: storms burn quota, honesty saves it.

        try:

            from director import issue as _issue2

            _consecutive_fail = 0

            _rulings: list = []

            # Standing retention law: slots 1-2 retention-focus (rematch

            # missions first), 3-4 normal scout+diet. Bent, never broken:

            # empty slots fall back to normal issue.

            _slots = retention_slots()

            try:

                from safe_state import write_json as _wjF

                _wjF(str(BASE / "output" / ".focus.json"),

                     {"date": _today(),

                      "titles": [_s.get("topic", "") for _s in _slots],

                      "kinds": [_s.get("kind", "") for _s in _slots]})

            except Exception:  # noqa: BLE001

                pass

            # Viewer-verdict doctrine: today's volume obeys retention.

            _vol = workday_volume()

            _emit("produce", "working",

                  f"JARVIS: shift volume {_vol} (retention rules)")

            for _vi in range(1, _vol + 1):

                _slot = {}

                try:

                    if stop_event is not None and stop_event.is_set():

                        _emit("produce", "done",

                              "JARVIS: stopped by user — shift ends early")

                        break

                    if _vi <= 2 and (_vi - 1) < len(_slots):

                        _slot = _slots[_vi - 1]

                        _vd = {"topic": _slot.get("topic", ""),

                               "niche": _slot.get("niche", "Finance"),

                               "voice": (_d or {}).get("voice"),

                               "retention_mission": _slot.get("kind", ""),

                               "baseline": _slot.get("baseline")}

                        _emit("produce", "working",

                              f"JARVIS: retention slot {_vi} "

                              f"[{_slot.get('kind')}]")

                    else:

                        _vd = _d if _vi == 1 else (_issue2() or {})

                except Exception:  # noqa: BLE001

                    _vd = {}

                _vtopic = str((_vd or {}).get("topic", ""))

                _vslot = str((_vd or {}).get("retention_mission", "")

                             or ("retention" if _vi <= 2 and _slot else

                                 "normal"))

                if not _vtopic:

                    _vids.append({"n": _vi, "topic": "", "verdict": "skipped",

                                   "output": None, "t": _now()})

                    continue

                # Same-shift repeat guard: issue-sourced videos must not

                # twin an earlier video today (proven 2026-10-04: 3x the

                # same Chatgpt topic in 10 min -- each issue() returned

                # the same diet row). Re-issue up to twice; retention

                # missions are curated distinct and pass through.

                if not _slot:

                    try:

                        from content_gen import topic_twins as _twW

                        _picked = [str(_v.get("topic", "")) for _v in _vids

                                   if str(_v.get("topic", ""))]

                        for _retry in range(2):

                            _dup = False

                            for _pt in _picked:

                                try:

                                    if _twW(_vtopic, [_pt]) or _twW(_pt, [_vtopic]):



                                        _dup = True

                                        break

                                except Exception:  # noqa: BLE001

                                    continue

                            if not _dup:

                                break

                            _vd = (_issue2() or {})

                            _vtopic = str((_vd or {}).get("topic", ""))

                            if not _vtopic:

                                break

                    except Exception:  # noqa: BLE001

                        pass

                    if not _vtopic:

                        _vids.append({"n": _vi, "topic": "",

                                      "verdict": "skipped",

                                      "output": None, "t": _now()})

                        continue

                    # Deterministic diet rows repeat: if re-issues still

                    # twin an earlier video, skip LOUDLY (the twin block

                    # would abort it seconds later -- same outcome, no

                    # burned sourcing, honest log line).

                    try:

                        from content_gen import topic_twins as _twW2

                        _still = False

                        for _pt in [str(_v.get("topic", "")) for _v in _vids

                                    if str(_v.get("topic", ""))]:

                            try:

                                if _twW2(_vtopic, [_pt]) or _twW2(_pt, [_vtopic]):



                                    _still = True

                                    break

                            except Exception:  # noqa: BLE001

                                continue

                        if _still:

                            _emit("produce", "done",

                                  f"JARVIS: video {_vi} skipped — twin of "

                                  f"an earlier video today, no reruns")

                            _vids.append({"n": _vi, "topic": _vtopic,

                                          "verdict": "skipped (twin)",

                                          "output": None, "t": _now()})

                            continue

                    except Exception:  # noqa: BLE001

                        pass

                try:

                    _tr = run_table(_vtopic, f"working-day table {_vi}")

                    _rulings.append(f"v{_vi}: "

                                    f"{str(_tr.get('ruling', ''))[:60]}")

                    # Only the table's ABSOLUTES stop a camera. R-1 used to
                    # gate on winner == "hold", which its own rubber-stamp
                    # rule returned for a unanimous SHIP -- so the machine
                    # killed the topics every hand approved, while a topic
                    # the crew unanimously vetoed, or that QA killed as a
                    # scam/guaranteed-income claim, rolled straight through
                    # to publish. The law had its finger on the wrong wire.
                    _win = str((_tr or {}).get("winner", ""))
                    if _win in ("park", "qa-safety"):
                        _emit("produce", "done",
                              f"JARVIS: video {_vi} dropped by the table - "
                              f"{str(_tr.get('ruling', ''))[:100]}")
                        _vids.append({"n": _vi, "topic": _vtopic,
                                      "verdict": f"dropped ({_win})",
                                      "output": None, "t": _now()})
                        continue
                    if (_tr or {}).get("rigor") == "rubber-stamp":
                        _emit("produce", "working",
                              f"JARVIS: video {_vi} rolls on a unanimous "
                              "table - the stamp is filed, the crew owes a "
                              "named risk at the next one")
                    elif (_tr or {}).get("rigor") == "plan":
                        # Not a stamp and not a sign-off: the table met before
                        # any ink existed. Say what judged the video instead of
                        # pretending the crew approved it.
                        _emit("produce", "working",
                              f"JARVIS: video {_vi} rolls on a plan ruling - "
                              "no draft was in the room, so the doors "
                              "downstream carry the judgment")
                    elif _win in ("qa", "none"):
                        _emit("produce", "working",
                              f"JARVIS: video {_vi} rolls despite "
                              f"{_win} - {str(_tr.get('ruling', ''))[:80]}")

                except Exception as _te:  # noqa: BLE001

                    _rulings.append(f"v{_vi}: table failed ({_te})")

                _emit("produce", "working",

                      f"JARVIS: cameras roll — video {_vi}/{WORKDAY_VIDEOS}: "

                      f"{_vtopic}"[:140])

                # G-4: lane-aware release slot. Multi-region topics drop

                # across IST/EST evenings; home lane keeps local rhythm.

                # Buffer grows per video (renders queue: video 4 lands

                # ~80 min after video 1 starts). A past slot would

                # misfire at insert, so future-only is load-bearing.

                _pub = None

                try:

                    from scout_diet import travels_well as _twG

                    from main import next_slots_tz as _nstG

                    _goes, _, _ = _twG(_vtopic)

                    _slotsG = _nstG(1, _goes,

                                    buffer_min=20 + _vi * 25) or []

                    if _slotsG:

                        _pub = _slotsG[0]

                        _emit("produce", "working",

                              f"JARVIS: releasing "

                              f"{'worldwide evenings' if _goes else 'home rhythm'}"

                              f" — {_pub[:16]}")

                except Exception:  # noqa: BLE001

                    pass

                try:

                    _rr = run_with_crew(

                        _vtopic, (_vd or {}).get("niche", "Finance"),

                        (_vd or {}).get("voice"), True, True,

                        stop_event=stop_event, publish_at=_pub)

                except RuntimeError as _re:

                    if "STOPPED_BY_USER" in str(_re):

                        raise

                    _rr = {"output": None, "verdict": f"failed ({_re})"}

                except Exception as _re:  # noqa: BLE001

                    _rr = {"output": None, "verdict": f"failed ({_re})"}

                _vout = (_rr or {}).get("output")

                _vverdict = (_rr or {}).get("verdict", "?")

                _vids.append({"n": _vi, "topic": _vtopic,

                              "slot": _vslot,

                              "verdict": _vverdict, "output": _vout,

                              "t": _now()})

                if _vout:

                    _outs.append(_vout)

                    _consecutive_fail = 0

                    _emit("produce", "working",

                          f"JARVIS: video {_vi}/{WORKDAY_VIDEOS} shipped — "

                          f"{_vverdict}"[:140])

                else:

                    _consecutive_fail += 1

                    _emit("produce", "working",

                          f"JARVIS: video {_vi} failed ({_vverdict}) — "

                          f"moving on"[:140])

                    if _consecutive_fail >= 2 and _vi < WORKDAY_VIDEOS:

                        _emit("produce", "working",

                              "JARVIS: 2 straight failures — parking the "

                              "rest, quota is not fireworks")

                        break

            _phases["produce"] = (

                f"{len(_outs)}/{len(_vids)} shipped" +

                (f" -> {', '.join(_P(_o).name for _o in _outs)}"

                 if _outs else " — nothing shipped"))

            if _rulings:

                _phases["table"] = "; ".join(_rulings)[:200]

            _emit("produce", "done", f"JARVIS: {_phases['produce']}"[:150])

        except Exception as e:  # noqa: BLE001

            if "STOPPED_BY_USER" in str(e):

                _phases["produce"] = "stopped by user"

                _emit("produce", "done", "JARVIS: stopped by user")

                raise

            _phases["produce"] = f"failed honestly ({e})"

            _emit("produce", "failed", _phases["produce"])

        # 7. Team review + score + clubhouse close the day.

        try:

            _emit("review", "working",

                  f"JARVIS: team watches the {len(_outs)} finals together")

            score_day()

            _c = clubhouse()

            _phases["clubhouse"] = ", ".join(

                n for n, _ in _c.get("top3", [])) or "no scores"

            _emit("review", "done", "JARVIS: review sealed")

            _emit("clubhouse", "done",

                  f"JARVIS seals the day — top: {_phases['clubhouse']}")

        except Exception as e:  # noqa: BLE001

            _phases["clubhouse"] = f"failed honestly ({e})"

            _emit("clubhouse", "failed", _phases["clubhouse"])

        log_room("table", "WORKING DAY sealed: " +

                 "; ".join(f"{k}={v}" for k, v in _phases.items())[:200])

    except Exception as e:  # noqa: BLE001

        if "STOPPED_BY_USER" in str(e):

            raise

        _phases["fatal"] = f"failed honestly ({e})"

    return {"phases": _phases, "output": _outs, "videos": _vids}





def one_pager() -> dict:

    """R-3 nightly one-pager: top-1 lesson + top-1 debt + owner, wins /

    losses / debt named. Written to output/.onepager_<date>.md. Raw

    pruned after digest: crew talk older than 7d is trimmed (digest SHA

    kept in .digests.jsonl — unread logs = unwritten). Never raises."""

    import datetime as _dtO

    _d = {"date": _today(), "lesson": "none filed today",

          "debt": "none on the books", "wins": 0, "losses": 0,

          "digest_sha": ""}

    try:

        from studio_agents import load_lessons, lesson_quality

        _les = [e for e in (load_lessons(200) or [])

                if str(e.get("time", "")) == _today()]

        if _les:

            _best = max(_les,

                        key=lambda e: (lesson_quality(e)[0],

                                       str(e.get("lesson", ""))))

            _d["lesson"] = (f"{_best.get('agent')}: "

                            f"{str(_best.get('lesson', ''))[:160]} "

                            f"[{lesson_quality(_best)[1]}]")

        import glob as _gbO

        import collections as _coO

        _errs = _coO.Counter()

        _cut = (_dtO.date.today() - _dtO.timedelta(days=7)).isoformat()

        for _fp in _gbO.glob(str(BASE / "output" / ".fail_receipts.jsonl")):

            try:

                for _ln in open(_fp, encoding="utf-8",

                                errors="replace"):

                    try:

                        _e = _json.loads(_ln)

                    except Exception:  # noqa: BLE001

                        continue

                    try:
                        from failreceipt import is_fault as _flt
                    except Exception:  # noqa: BLE001
                        _flt = lambda _r: True  # noqa: E731
                    if str(_e.get("ts", ""))[:10] >= _cut and _flt(_e):

                        _errs[str(_e.get("error_class", "?")) +

                              "::" + str(_e.get("error", ""))[:60]] += 1

            except Exception:  # noqa: BLE001

                continue

        try:

            _parked = list((BASE / "output" / ".parked").glob("*.json"))

        except Exception:  # noqa: BLE001

            _parked = []

        if _errs:

            _top, _n = _errs.most_common(1)[0]

            _d["debt"] = f"{_top} (x{_n} this week)"

        elif _parked:

            _d["debt"] = f"{len(_parked)} parked video(s) awaiting retry"

        try:

            from studio_agents import MEMORY_FILE as _memF

            _mem = _json.loads(_memF.read_text(encoding="utf-8")) or {}

            for _ag, _s in (_mem.items() if isinstance(_mem, dict)

                            else []):

                _d["wins"] += int((_s or {}).get("wins", 0) or 0)

                _d["losses"] += int((_s or {}).get("fails", 0) or 0)

        except Exception:  # noqa: BLE001

            pass

        _body = (f"# JOJO one-pager — {_d['date']}\n\n"

                 f"Top lesson: {_d['lesson']}\n\nTop debt: {_d['debt']}\n\n"

                 f"Wins: {_d['wins']} / Losses: {_d['losses']} / "

                 f"Owner: boss\n")

        _op = BASE / "output" / f".onepager_{_d['date']}.md"

        _op.write_text(_body, encoding="utf-8")

        try:

            import hashlib as _hhO

            _d["digest_sha"] = _hhO.sha256(

                _body.encode("utf-8")).hexdigest()[:16]

            from safe_state import append_jsonl as _ajO

            _ajO(str(BASE / "output" / ".digests.jsonl"),

                 {"date": _d["date"], "sha": _d["digest_sha"],

                  "file": _op.name}, bound=365)

        except Exception:  # noqa: BLE001

            pass

        # Raw pruned after digest: talk older than 7d trims to tail.

        try:

            _tp = BASE / "output" / ".crew_talk.jsonl"

            if _tp.exists():

                _ls = _tp.read_text(encoding="utf-8",

                                    errors="replace").splitlines()

                if len(_ls) > 2000:

                    _tp.write_text("\n".join(_ls[-2000:]) + "\n",

                                   encoding="utf-8")

                    _d["pruned_talk"] = len(_ls) - 2000

        except Exception:  # noqa: BLE001

            pass

        log_room("clubhouse", f"one-pager filed ({_d['digest_sha']})")

    except Exception:  # noqa: BLE001

        pass

    return _d





if __name__ == "__main__":

    _ap = argparse.ArgumentParser(description="JOJO Company engine")

    _ap.add_argument("--table", default="",

                     help="Convene the table: --table \"topic\"")

    _ap.add_argument("--kpi", action="store_true")

    _ap.add_argument("--clubhouse", action="store_true")

    _ap.add_argument("--study-pack", action="store_true")

    _ap.add_argument("--exam-day", action="store_true",

                     help="Run academy exams (feeds KPI learning)")

    _ap.add_argument("--battle", action="store_true",

                     help="Demo QA battle on synthetic votes")

    _ap.add_argument("--workday", action="store_true",

                     help="Full working day: exams, directive, study, "

                          "table, produce, clubhouse")

    _ap.add_argument("--daily", action="store_true",

                     help="Daily scheduled pass (no render): exams, KPI, "

                          "clubhouse. Meant for Task Scheduler, 08:00.")

    _ap.add_argument("--one-pager", action="store_true",

                     help="R-3 nightly digest: top lesson + top debt + "

                          "wins/losses, then prune raw talk.")

    _ap.add_argument("--install-daily", action="store_true",

                      help="Register Windows Task Scheduler daily 08:00 run "

                           "of --daily (needs admin).")

    _ap.add_argument("--sync-scan", action="store_true",

                      help="Scan all JOJO locations and update manifest.")

    _ap.add_argument("--sync", action="store_true",

                      help="Sync all JOJO copies to primary (local → flash → cloud).")

    _ap.add_argument("--sync-dry", action="store_true",

                      help="Dry-run sync (show what would change).")

    _ap.add_argument("--sync-status", action="store_true",

                      help="Show sync status of all JOJO copies.")

    _ap.add_argument("--rollback", default="",

                      help="Rollback to a snapshot: --rollback <snapshot_name>")

    _ap.add_argument("--rollback-target", default="",

                      help="Target path for rollback (default: local).")

    _ap.add_argument("--list-rollbacks", action="store_true",

                      help="List available rollback snapshots.")

    _ap.add_argument("--create-rollback", default="",

                      help="Create rollback snapshot: --create-rollback [label]")

    _a = _ap.parse_args()

    if _a.table:

        run_table(_a.table, directive=_a.table)

    elif _a.kpi:

        _s = score_day()

        for _n, _v in sorted(_s.items(), key=lambda kv: -kv[1]["total"]):

            print(f"   {_n}: total {_v['total']} "

                  f"(healthy {_v['healthy']}, work {_v['work']}, "

                  f"fixer {_v['fixer']})")

    elif _a.clubhouse:

        clubhouse()

    elif _a.study_pack:

        study_pack()

    elif _a.exam_day:

        try:

            from studio_agents import build_crew, examine

            _c, _ = build_crew()

            _r = examine(_c)

            for _n, _v in _r.items():

                print(f"   {_n}: {_v.get('score')} — "

                      f"{'CERTIFIED' if _v.get('pass') else 'STUDYING'}")

        except Exception as _e:  # noqa: BLE001

            print(f"exam day failed honestly: {_e}")

    elif _a.battle:

        _demo = {"script": {"ship": True, "reason": "teaches 8/8"},

                 "voice": {"ship": True, "reason": "matches"},

                 "clips": {"ship": True, "reason": "filmable"},

                 "render": {"ship": True, "reason": "holds"},

                 "sound": {"ship": True, "reason": "ducks"},

                 "merge": {"ship": True, "reason": "one file"},

                 "upload": {"ship": True, "reason": "ready"},

                 "foreman": {"ship": True, "reason": "directive carried"},

                 "qa": {"ship": False, "reason": "hook whispers"}}

        _r = decide_qa_battle(_demo)

        print(f"\nBATTLE: {_r['ruling']}\n")

        for _x in _r["actionables"]:

            print("  -", _x)

    elif _a.workday:

        _r = start_workday()

        for _k, _v in _r.get("phases", {}).items():

            print(f"   {_k}: {_v}")

        print(f"\nWORKDAY output: {_r.get('output')}\n")

    elif _a.daily:

        # The 08:00 heartbeat. Stamped before the exam gate, not after it:

        # this job also does the KPI, the clubhouse and the one-pager, and

        # "the exams deferred because the box was busy" is a run that ran.

        try:

            from health import stamp as _hbD

            _hbD("daily")

        except Exception:  # noqa: BLE001

            pass

        # IDLE-MEANS-IDLE: the 08:00 scheduled exams defer on a busy

        # box (logged, tried tomorrow). Explicit exam taps and the

        # workday run regardless: user intent outranks background.

        try:

            import sys as _sysD

            _sysD.path.insert(0, str(BASE))

            from train_loop import box_idle as _biD

            _gd = _biD("daily-exams") or {}

            if not _gd.get("idle"):

                print("daily exams deferred: box busy ("

                      + "; ".join(_gd.get("reasons", [])) + ")")

            else:

                from studio_agents import build_crew, examine

                _c, _ = build_crew()

                _r = examine(_c)

                print("exams: " + ", ".join(

                    f"{n} {v.get('score', '?')}" for n, v in _r.items()))

        except Exception as e:  # noqa: BLE001

            print(f"daily exams failed honestly: {e}")

        _s = score_day()

        _c2 = clubhouse()

        print("clubhouse: " + ", ".join(n for n, _ in _c2.get("top3", [])))

        _op = one_pager()

        print(f"one-pager: {_op.get('digest_sha')} — "

              f"{str(_op.get('lesson', ''))[:80]}")

        print("DAILY done.")

    elif _a.one_pager:

        _op = one_pager()

        print(f"one-pager: {_op.get('digest_sha')} — "

              f"{str(_op.get('lesson', ''))[:80]} / "

              f"{str(_op.get('debt', ''))[:80]}")

    elif _a.install_daily:

        try:

            import subprocess as _sp

            _cmd = (f'schtasks /create /tn "JOJO Daily" /tr '

                    f'"\\"{_os.getenv("PYTHON", "python")}\\" '

                    f'\\"{BASE / "company.py"}\\" --daily" '

                    f'/sc daily /st 08:00 /f')

            _r = _sp.run(_cmd, capture_output=True, text=True, timeout=60)

            print((_r.stdout or "") + (_r.stderr or ""))

            if _r.returncode != 0:

                print("Needs admin: right-click Terminal → Run as "

                      "administrator, retry.")

        except Exception as e:  # noqa: BLE001

            print(f"schedule failed honestly: {e}")

    elif _a.sync_scan:

        try:

            from sync_protocol import scan_locations, save_manifest, sync_status

            m = scan_locations()

            save_manifest(m)

            print(sync_status())

        except Exception as e:

            print(f"sync scan failed: {e}")

    elif _a.sync_status:

        try:

            from sync_protocol import sync_status

            print(sync_status())

        except Exception as e:

            print(f"sync status failed: {e}")

    elif _a.sync:

        try:

            from sync_protocol import sync_all

            print(_json.dumps(sync_all(), indent=1))

        except Exception as e:

            print(f"sync failed: {e}")

    elif _a.sync_dry:

        try:

            from sync_protocol import sync_all

            print(_json.dumps(sync_all(dry_run=True), indent=1))

        except Exception as e:

            print(f"sync dry-run failed: {e}")

    elif _a.rollback:

        try:

            from sync_protocol import rollback_to

            target = _P(_a.rollback_target) if _a.rollback_target else BASE

            print(_json.dumps(rollback_to(_a.rollback, target), indent=1))

        except Exception as e:

            print(f"rollback failed: {e}")

    elif _a.list_rollbacks:

        try:

            from sync_protocol import list_rollbacks

            print(_json.dumps(list_rollbacks(), indent=1))

        except Exception as e:

            print(f"list rollbacks failed: {e}")

    elif _a.create_rollback:

        try:

            from sync_protocol import create_rollback

            print(create_rollback(BASE, _a.create_rollback))

        except Exception as e:

            print(f"create rollback failed: {e}")

    else:

        _ap.print_help()
