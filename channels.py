"""MEGA-C channel registry + overlap guard. No channel is created
here and no OAuth is consented here (OWNER UNCLICKABLES) -- this is
the machinery a second channel plugs into the day the owner creates
it: namespaces, guards, metering. Never raises."""
import json as _json
import os as _os

BASE = _os.path.dirname(_os.path.abspath(__file__))
REGISTRY = _os.path.join(BASE, "output", ".channels.json")


def _load():
    try:
        with open(REGISTRY, encoding="utf-8") as _f:
            return _js_loads(_f.read()) or {}
    except Exception:  # noqa: BLE001
        return {}


def _js_loads(s):
    return _json.loads(s)


def registry() -> dict:
    """{chan_id: {dir, niche, voice, oauth_token, quota, conjob_hours,
    created}}. 'main' always exists (the current channel). Never raises.
    """
    try:
        _r = _load()
        if "main" not in _r:
            from content_gen import BRAND_HANDLE as _BH
            from content_gen import SITE_PROMO as _SU
            _r["main"] = {"dir": "output", "niche": "mixed",
                          "voice": "rotation", "oauth_token": "token.json",
                          "handle": str(_BH or ""),
                          "promo": str(_SU or ""),
                          "quota": {"data_units_day": 10000},
                          "conjob_hours": {"ship": 9, "outcomes": 22,
                                           "pulse": "hourly"},
                          "created": "always"}
            try:
                _os.makedirs(_os.path.dirname(REGISTRY), exist_ok=True)
                with open(REGISTRY, "w", encoding="utf-8") as _f:
                    _f.write(_json.dumps(_r, indent=1))
            except Exception:  # noqa: BLE001
                pass
        # Backfill: entries staged before handles existed get main's
        # handle/promo ONLY for main itself. Non-main entries keep "" —
        # the second room advertises itself or nothing.
        try:
            from content_gen import BRAND_HANDLE as _BH2
            from content_gen import SITE_PROMO as _SU2
            _dirty = False
            for _cid, _ent in _r.items():
                if not isinstance(_ent, dict):
                    continue
                if _cid == "main":
                    if not _ent.get("handle"):
                        _ent["handle"] = str(_BH2 or "")
                        _dirty = True
                    # An empty house site means no pipe to advertise, and a
                    # label with nothing after the colon is worse than silence.
                    if not _ent.get("promo") and _SU2:
                        _ent["promo"] = str(_SU2)
                        _dirty = True
                else:
                    if "handle" not in _ent:
                        _ent["handle"] = ""
                        _dirty = True
                    if "promo" not in _ent:
                        _ent["promo"] = ""
                        _dirty = True
            if _dirty:
                with open(REGISTRY, "w", encoding="utf-8") as _f:
                    _f.write(_json.dumps(_r, indent=1))
        except Exception:  # noqa: BLE001
            pass
        return _r
    except Exception:  # noqa: BLE001
        return {"main": {"dir": "output"}}


def channel_dir(chan: str) -> str:
    """Output namespace for a channel: output/ for main,
    output/<chan>/ for the rest. Never raises."""
    try:
        if not chan or chan == "main":
            return _os.path.join(BASE, "output")
        _r = registry()
        _d = str((_r.get(chan, {}) or {}).get("dir", "")).strip()
        if not _d:
            _d = _os.path.join("output", "".join(
                c for c in str(chan) if c.isalnum() or c in "-_")[:24])
        _p = _d if _os.path.isabs(_d) else _os.path.join(BASE, _d)
        return _p
    except Exception:  # noqa: BLE001
        return _os.path.join(BASE, "output")


def current_channel() -> str:
    """JOJO_CHANNEL env selects the lane (default main). Never raises."""
    try:
        return (_os.getenv("JOJO_CHANNEL", "") or "main").strip() or "main"
    except Exception:  # noqa: BLE001
        return "main"


def overlap_check(topic: str, title: str = "", voice: str = "") -> dict:
    """Cross-channel overlap guard: a new channel's candidate must share
    NO topics/titles/voices with main's ledgers. Returns
    {ok, collisions[]}. Refuses loudly (ok False + reasons), never
    silently. Pure file reads. Never raises."""
    import os as _o2
    _hits = []
    try:
        from content_gen import topic_twins as _tw
    except Exception:  # noqa: BLE001
        _tw = None
    try:
        _main = _os.path.join(BASE, "output")
        _titles = []
        for _fn in (".uploads.json", ".used_titles.json"):
            try:
                _d = _json.loads(open(_os.path.join(_main, _fn),
                                     encoding="utf-8").read()) or []
                for _e in _d:
                    _t = _e.get("title", "") if isinstance(
                        _e, dict) else str(_e)
                    if _t:
                        _titles.append(str(_t))
            except Exception:  # noqa: BLE001
                continue
        for _cand, _kind in ((topic, "topic"), (title, "title")):
            if not _cand:
                continue
            for _t in _titles:
                try:
                    if _cand.strip().lower() == _t.strip().lower() or \
                            (_tw is not None and (
                                _tw(_cand, [_t]) or _tw(_t, [_cand]))):
                        _hits.append(f"{_kind} twins aired '{_t[:60]}'")
                        break
                except Exception:  # noqa: BLE001
                    continue
        if voice:
            _used_voices = set()
            try:
                for _ln in open(_o2.path.join(
                        BASE, "output", ".forge", "outcomes.jsonl"),
                        encoding="utf-8"):
                    try:
                        _v = _json.loads(_ln).get("voice", "")
                        if _v:
                            _used_voices.add(str(_v))
                    except Exception:  # noqa: BLE001
                        continue
            except Exception:  # noqa: BLE001
                pass
            if not _used_voices:
                # Outcomes predate the voice column (backfill lands on
                # the next Outcomes run): fall back to timings sidecars,
                # which carry every rendered voice since D-10.
                try:
                    import glob as _gbV
                    for _tf in _gbV.glob(_o2.path.join(
                            BASE, "assets", "audio", "*.timings.json")):
                        try:
                            _vv = _json.loads(open(
                                _tf, encoding="utf-8").read()) or {}
                            if _vv.get("voice_requested"):
                                _used_voices.add(
                                    str(_vv.get("voice_requested")))
                        except Exception:  # noqa: BLE001
                            continue
                except Exception:  # noqa: BLE001
                    pass
            if str(voice) in _used_voices:
                _hits.append(f"voice '{voice}' already on main")
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "collisions": [f"check crashed: {e}"]}
    if _hits:
        return {"ok": False, "collisions": _hits[:5]}
    return {"ok": True, "collisions": []}


def register_channel(chan_id: str, niche: str, voice: str,
                     handle: str = "", promo: str = "") -> dict:
    """Stage a second channel (namespace + locked voice + staggered
    conjob hours + its OWN handle/promo). Does NOT create the YouTube
    channel or consent OAuth -- owner does both, then drops the token
    at the registry's oauth_token path. Empty handle/promo stays empty:
    the second room advertises itself or nothing, never main's brand.
    Returns the entry. Never raises."""
    import datetime as _dt
    try:
        _cid = "".join(c for c in str(chan_id or "")
                       if c.isalnum() or c in "-_")[:24] or "chan2"
        _r = registry()
        if _cid in _r:
            return _r[_cid]
        _entry = {"dir": _os.path.join("output", _cid),
                  "niche": str(niche or "stories"),
                  "voice": str(voice or "kokoro-michael"),
                  "voice_locked": True,
                  "oauth_token": f"token.{_cid}.json",
                  "handle": str(handle or ""),
                  "promo": str(promo or ""),
                  "quota": {"data_units_day": 10000},
                  "conjob_hours": {"ship": 21, "outcomes": 10,
                                   "pulse": "hourly"},
                  "created": _dt.datetime.now().isoformat(
                      timespec="minutes"),
                  "oauth": "PENDING owner consent"}
        try:
            _os.makedirs(_os.path.join(BASE, _entry["dir"], ".forge"),
                         exist_ok=True)
        except Exception:  # noqa: BLE001
            pass
        _r[_cid] = _entry
        try:
            with open(REGISTRY, "w", encoding="utf-8") as _f:
                _f.write(_json.dumps(_r, indent=1))
        except Exception:  # noqa: BLE001
            pass
        return _entry
    except Exception:  # noqa: BLE001
        return {}


def channel_handle(chan: str = "") -> str:
    """Watermark handle for a lane (JOJO_CHANNEL or given). Main falls
    back to the house brand; chan-2 with no handle returns '' (stamps
    nothing). Never raises."""
    try:
        if not chan:
            chan = current_channel()
        _ent = (registry().get(chan, {}) or {})
        _h = str(_ent.get("handle", "") or "").strip()
        if _h:
            return _h
        if (chan or "main") == "main":
            try:
                from content_gen import BRAND_HANDLE as _BH3
                return str(_BH3 or "")
            except Exception:  # noqa: BLE001
                return ""
        return ""
    except Exception:  # noqa: BLE001
        return ""


def channel_promo(chan: str = "") -> str:
    """Description promo line for a lane. Same fallback law as the
    handle. Never raises."""
    try:
        if not chan:
            chan = current_channel()
        _ent = (registry().get(chan, {}) or {})
        _p = str(_ent.get("promo", "") or "").strip()
        if _p:
            return _p
        if (chan or "main") == "main":
            try:
                from content_gen import SITE_PROMO as _SP3
                return str(_SP3 or "")
            except Exception:  # noqa: BLE001
                return ""
        return ""
    except Exception:  # noqa: BLE001
        return ""


def handle_ok(chan: str = "", handle: str = "") -> tuple:
    """Mismatch = PARK: a non-main lane stamping main's handle (or any
    handle while registered handleless) is a brand fork. Returns
    (ok, reason). Never raises."""
    try:
        if not chan:
            chan = current_channel()
        if (chan or "main") == "main":
            return (True, "main lane")
        _reg = str((registry().get(chan, {}) or {}).get("handle", "")
                   or "").strip()
        _got = str(handle or "").strip()
        if not _reg:
            if _got:
                return (False, f"{chan} is handleless but stamps "
                               f"'{_got[:30]}'")
            return (True, "handleless lane stamps nothing")
        if _got and _got != _reg:
            return (False, f"{chan} stamps '{_got[:30]}', registered "
                           f"'{_reg[:30]}'")
        try:
            from content_gen import BRAND_HANDLE as _BH4
            if _reg == str(_BH4 or "") and _reg:
                return (False, f"{chan} wears main's handle")
        except Exception:  # noqa: BLE001
            pass
        return (True, "handle matches registry")
    except Exception as e:  # noqa: BLE001
        return (False, f"handle check failed: {e}")
