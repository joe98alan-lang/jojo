"""First-run setup: a buyer's install becomes HIS install.

A fresh copy ships with no keys (the author's never travel). Instead of
leaving a new owner to find 14 env variables across 5 pages, the app opens
this wizard once and fills them in the order the pipeline needs them.

Nothing here is a formality: every green mark is earned by a live call to
that provider, and a dead internet connection is reported as a dead
connection -- never as a bad key. The decision to OPEN the wizard is local
and instant, so a configured machine is never nagged and never waits on
the network to show its window.
"""
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
STATE = BASE / "output" / ".first_run.json"
ENV_FILE = str(BASE / ".env")

from theme import (CANVAS, SURFACE, RAISED, OVERLAY, HOVER, HAIRLINE,
                   HAIRLINE_STRONG, INK, BODY, MUTED, FAINT,
                   ACCENT, ACCENT_SOFT, ON_ACCENT,
                   PRIMARY, PRIMARY_HOVER, ON_PRIMARY,
                   SUCCESS, SUCCESS_BG, WARNING, DANGER, DANGER_BG,
                   FONT_DISPLAY, FONT_H1, FONT_BODY, FONT_BODY_BOLD,
                   FONT_SMALL, FONT_SMALL_BOLD, FONT_CAPTION,
                   S_2, S_4, S_8, S_12, S_16, S_20, S_24,
                   R_CTRL, R_CARD, R_MODAL, R_PILL,
                   H_SM, H_MD, H_LG, FIELD_MAX)

# The wizard is part of the product, so it wears the product's palette:
# every one of these is a theme token, and theme.py is where they change.
_BG = SURFACE
_FIELD = CANVAS
_BORDER = HAIRLINE
_TEXT = INK
_MUTED = MUTED
_OK = SUCCESS
_BAD = DANGER
_ACCENT = ACCENT

_PLACEHOLDERS = {"paste", "your", "yours", "xxx", "replace", "example",
                 "changeme", "placeholder", "todo", "none", "free", "key"}


def _env_raw(name: str) -> str:
    return (os.getenv(name, "") or "").strip().strip("\"'")


def _env(name: str) -> str:
    """A key still holding the shipped placeholder text counts as absent --
    otherwise a fresh buyer is told 'Pexels rejected your key' about a
    string that was never a key. Values are split on punctuation, so a real
    blob like sk-AbcYourDef keeps 'your' inside one token and never trips
    this."""
    _v = _env_raw(name)
    if not _v or " " in _v:
        return ""
    _toks = {t for t in re.split(r"[^0-9A-Za-z]+", _v.lower()) if t}
    return "" if _toks & _PLACEHOLDERS else _v


def _load_env() -> None:
    """Pull .env into os.environ before anything asks whether a key exists.
    The app's own pages load it lazily, so a decision made at boot used to
    see an empty environment and nag a fully configured machine."""
    if os.environ.get("JOJO_TEST") == "1":
        return
    try:
        from dotenv import load_dotenv
        load_dotenv(ENV_FILE, override=False)
    except Exception:  # noqa: BLE001
        pass
    try:
        if Path(ENV_FILE).exists():
            for _ln in open(ENV_FILE, encoding="utf-8"):
                _m = re.match(r"^([A-Z_0-9]+)=(.*)$", _ln.strip())
                if _m and _m.group(1) not in os.environ:
                    os.environ[_m.group(1)] = _m.group(2).strip().strip(
                        "\"'")
    except Exception:  # noqa: BLE001
        pass


def _save(name: str, value: str) -> None:
    """Write one key to .env and make it live for this process at once."""
    try:
        from dotenv import set_key
        Path(ENV_FILE).touch(exist_ok=True)
        set_key(ENV_FILE, name, value or "")
    except Exception:  # noqa: BLE001
        try:
            with open(ENV_FILE, "a", encoding="utf-8") as _f:
                _f.write(f"{name}={value}\n")
        except Exception:  # noqa: BLE001
            pass
    if value:
        os.environ[name] = value
    else:
        os.environ.pop(name, None)


# ------------------------------------------------------- connectivity
_NET = {"at": 0.0, "ok": False}
_NET_TTL = 45.0


def net_ok(force: bool = False) -> bool:
    """Can this machine reach the internet at all? Probed against an
    endpoint that answers in milliseconds and costs nothing, cached so a
    five-field form does not fire five lookups. Never raises."""
    try:
        if not force and time.time() - _NET["at"] < _NET_TTL:
            return _NET["ok"]
        _NET["at"] = time.time()
        import requests
        for _url in ("http://clients3.google.com/generate_204",
                     "https://www.cloudflare.com/cdn-cgi/trace"):
            try:
                if requests.get(_url, timeout=4).status_code in (200, 204):
                    _NET["ok"] = True
                    return True
            except Exception:  # noqa: BLE001
                continue
        _NET["ok"] = False
        return False
    except Exception:  # noqa: BLE001
        return False


OFFLINE = "No internet from this machine, so nothing could be checked yet."


def _get(url, headers=None, params=None, timeout=12):
    import requests
    return requests.get(url, headers=headers or {}, params=params or {},
                        timeout=timeout)


def _gate(key: str, label: str):
    """Shared front door for every key check: nothing is called a bad key
    until the machine knows it can reach the internet. True means 'carry
    on, here is the value'."""
    _v = _env(key)
    if not _v:
        return None, f"No {label} entered yet."
    if not net_ok():
        return None, OFFLINE
    return _v, None


# ---------------------------------------------------- per-key live checks
def check_gemini():
    g = _gate("GEMINI_API_KEY", "Gemini key")
    if g[0] is None:
        return g
    try:
        r = _get("https://generativelanguage.googleapis.com/v1beta/models",
                 params={"key": g[0]})
        if r.status_code == 200:
            return True, "Gemini answered - that key is good."
        if r.status_code in (400, 403):
            return False, "Gemini does not recognise this key."
        return False, f"Gemini answered HTTP {r.status_code}."
    except Exception as e:  # noqa: BLE001
        return False, f"Could not reach Gemini ({e})."


def check_groq():
    g = _gate("GROQ_API_KEY", "Groq key")
    if g[0] is None:
        return g
    try:
        r = _get("https://api.groq.com/openai/v1/models",
                 headers={"Authorization": f"Bearer {g[0]}"})
        if r.status_code == 200:
            return True, "Groq answered - backup writer live."
        if r.status_code in (401, 403):
            return False, "Groq does not recognise this key."
        return False, f"Groq answered HTTP {r.status_code}."
    except Exception as e:  # noqa: BLE001
        return False, f"Could not reach Groq ({e})."


def check_pexels():
    g = _gate("PEXELS_API_KEY", "Pexels key")
    if g[0] is None:
        return g
    try:
        r = _get("https://api.pexels.com/v1/curated",
                 headers={"Authorization": g[0]}, params={"per_page": 1})
        if r.status_code == 200 and (r.json() or []):
            return True, "Pexels is sending clips."
        if r.status_code in (401, 403):
            return False, "Pexels turned this key away."
        return False, f"Pexels answered HTTP {r.status_code}."
    except Exception as e:  # noqa: BLE001
        return False, f"Could not reach Pexels ({e})."


def check_pixabay():
    g = _gate("PIXABAY_API_KEY", "Pixabay key")
    if g[0] is None:
        return g
    try:
        r = _get("https://pixabay.com/api/",
                 params={"key": g[0], "q": "money", "per_page": 3})
        if r.status_code == 200:
            return True, "Pixabay answered too."
        if r.status_code in (400, 403):
            return False, "Pixabay turned this key away."
        return False, f"Pixabay answered HTTP {r.status_code}."
    except Exception as e:  # noqa: BLE001
        return False, f"Could not reach Pixabay ({e})."


def check_elevenlabs():
    g = _gate("ELEVENLABS_API_KEY", "ElevenLabs key")
    if g[0] is None:
        return g
    try:
        r = _get("https://api.elevenlabs.io/v1/user",
                 headers={"xi-api-key": g[0]})
        if r.status_code == 200:
            _tier = ""
            try:
                _tier = str(((r.json() or {}).get("subscription")
                             or {}).get("tier", ""))
            except Exception:  # noqa: BLE001
                pass
            return True, f"ElevenLabs answered ({_tier or 'plan unknown'})."
        if r.status_code == 401:
            return False, "ElevenLabs turned this key away."
        return False, f"ElevenLabs answered HTTP {r.status_code}."
    except Exception as e:  # noqa: BLE001
        return False, f"Could not reach ElevenLabs ({e})."


def check_hf():
    g = _gate("HF_TOKEN", "HuggingFace token")
    if g[0] is None:
        return g
    try:
        r = _get("https://huggingface.co/api/whoami-v2",
                 headers={"Authorization": f"Bearer {g[0]}"})
        if r.status_code == 200:
            _nm = ""
            try:
                _nm = str((r.json() or {}).get("name", ""))
            except Exception:  # noqa: BLE001
                pass
            return True, f"HuggingFace knows you as {_nm or 'a member'}."
        if r.status_code in (401, 403):
            return False, "HuggingFace turned this token away."
        return False, f"HuggingFace answered HTTP {r.status_code}."
    except Exception as e:  # noqa: BLE001
        return False, f"Could not reach HuggingFace ({e})."


def check_instagram():
    """Use the same bounded, header-authenticated backend probe as the apps."""
    if not (_env("IG_USER_ID") and _env("IG_ACCESS_TOKEN")):
        return None, "Instagram left unhooked - the reels mirror stays off."
    try:
        from reels_engine import status
        result = status()
        return result.ok, result.detail
    except Exception:  # noqa: BLE001 - vendor exceptions may contain secrets
        return False, "Could not check Instagram; no credential details are shown."


def check_youtube():
    """upload_engine words this for humans already - do not re-prefix it, or
    the wizard reads the same sentence twice with a dash between."""
    try:
        from upload_engine import connection_status
        result = connection_status()
    except Exception:  # noqa: BLE001 - auth exceptions may contain secrets
        return False, "Could not check the channel; no credential details are shown."
    if result.ok:
        return True, result.detail
    if result.state == "misconfigured":
        return False, ("No Google sign-in file here yet. Pick the JSON you "
                       "downloaded, then press Connect.")
    return False, result.detail


CHECKS = {
    "GEMINI_API_KEY": ("Gemini key", check_gemini),
    "GROQ_API_KEY": ("Groq key", check_groq),
    "PEXELS_API_KEY": ("Pexels key", check_pexels),
    "PIXABAY_API_KEY": ("Pixabay key", check_pixabay),
    "ELEVENLABS_API_KEY": ("ElevenLabs key", check_elevenlabs),
    "HF_TOKEN": ("HuggingFace token", check_hf),
    "IG_USER_ID": ("Instagram id", check_instagram),
    "IG_ACCESS_TOKEN": ("Instagram token", check_instagram),
}

def _agg(step_keys, extra=None):
    """One verdict for a step from its keys' live checks. An optional key
    left empty does not sink the step; a required one does.

    Instagram is one credential split across two env keys, so both entries in
    CHECKS run the same probe. Without the _seen guard the wizard pays for the
    round-trip twice and prints the same sentence twice side by side.
    """
    _good, _bad = [], []
    _seen = set()
    for _k in step_keys:
        _label, _fn = CHECKS[_k]
        if _fn in _seen:
            continue
        _seen.add(_fn)
        _state, _detail = _fn()
        if _state is True:
            _good.append(_detail)
        elif _state is False:
            _bad.append(_detail)
        elif _k in _REQUIRED_KEYS:
            _bad.append(_detail)
    if extra is not None:
        _state, _detail = extra
        if _state is True:
            _good.insert(0, _detail)
        elif _state is False:
            _bad.insert(0, _detail)
    if _bad:
        return False, _bad[0]
    _uniq = list(dict.fromkeys(_good))
    return True, "  ".join(_uniq[:2]) or "Ready."


_REQUIRED_KEYS = {"PEXELS_API_KEY", "GEMINI_API_KEY"}


def probe_youtube():
    return check_youtube()


def probe_ai():
    _e = None
    try:
        from script_ai import available
        _e = (True, "The writer answers.") if available() else \
            (False, "The writer is still off.")
    except Exception:  # noqa: BLE001
        pass
    return _agg(["GEMINI_API_KEY", "GROQ_API_KEY"], extra=_e)


def probe_footage():
    return _agg(["PEXELS_API_KEY", "PIXABAY_API_KEY"])


def probe_voice():
    return _agg(["ELEVENLABS_API_KEY"])


def probe_extras():
    return _agg(["IG_USER_ID", "IG_ACCESS_TOKEN", "HF_TOKEN"])


STEPS = [
    {
        "id": "youtube",
        "title": "Your YouTube channel",
        "why": ("JOJO publishes to the channel you choose here. Nothing to "
                "paste: a browser tab opens, you pick the account, and the "
                "app remembers it."),
        "hint": ("Once, in Google Cloud: APIs & Services -> Credentials -> "
                 "Create credentials -> OAuth client ID (Desktop app) -> "
                 "Download JSON."),
        "keys": [],
        "required": True,
        "action": "youtube",
        "probe": probe_youtube,
    },
    {
        "id": "ai",
        "title": "The writer",
        "why": ("Scripts are drafted by a language model you supply. Without "
                "one, JOJO falls back to its built-in templates and still "
                "renders the video."),
        "hint": "aistudio.google.com -> Get API key -> copy the AIza... text.",
        "keys": ["GEMINI_API_KEY", "GROQ_API_KEY"],
        "required": False,
        "probe": probe_ai,
    },
    {
        "id": "footage",
        "title": "The clips",
        "why": ("Every shot in your video comes from a free stock library. "
                "Pexels is the one that matters; Pixabay only widens the "
                "pool."),
        "hint": ("pexels.com/api -> free key. Optional: "
                 "pixabay.com/documentation -> key."),
        "keys": ["PEXELS_API_KEY", "PIXABAY_API_KEY"],
        "required": True,
        "probe": probe_footage,
    },
    {
        "id": "voice",
        "title": "The voice",
        "why": ("Skip this and JOJO still talks: a local voice ships with "
                "the app. ElevenLabs sounds better and bills per second, so "
                "it stays your call."),
        "hint": "elevenlabs.io -> Profile -> API key.",
        "keys": ["ELEVENLABS_API_KEY"],
        "required": False,
        "probe": probe_voice,
    },
    {
        "id": "extras",
        "title": "Extras",
        "why": ("Only if you want the finished reel mirrored to Instagram, "
                "or images generated locally. Leave it empty and nothing "
                "breaks."),
        "hint": ("Meta business token, and optionally "
                 "huggingface.co/settings/tokens."),
        "keys": ["IG_USER_ID", "IG_ACCESS_TOKEN", "HF_TOKEN"],
        "required": False,
        "probe": probe_extras,
    },
]


def pending_steps():
    """Steps a fresh owner still has to do: required ones that do not pass."""
    out = []
    for _s in STEPS:
        if not _s.get("required"):
            continue
        try:
            ok, _ = _s["probe"]()
        except Exception:  # noqa: BLE001
            ok = False
        if not ok:
            out.append(_s)
    return out


def _ready_local() -> bool:
    """Can this copy ship, judged with no network at all? Deciding whether
    to open a window must never stall on five API calls."""
    _load_env()
    if not _env("PEXELS_API_KEY"):
        return False
    try:
        from upload_engine import TOKEN_FILE
        return Path(TOKEN_FILE).exists()
    except Exception:  # noqa: BLE001
        return False


def setup_needed() -> bool:
    """True on a copy that cannot ship yet, and only until the owner has
    seen this exact state and said 'later'."""
    if (_env("JOJO_TEST") or os.getenv("JOJO_TEST", "")).strip() in (
            "1", "true", "yes", "on"):
        return False
    if _ready_local():
        return False
    _p = [s for s in STEPS if s.get("required")]
    try:
        _d = json.loads(STATE.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return True
    return _d.get("deferred") != _fingerprint(_p)


def _fingerprint(steps) -> str:
    return ",".join(sorted(_s["id"] for _s in steps))


def _record(**kw) -> None:
    try:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        _d = {}
        if STATE.exists():
            _d = json.loads(STATE.read_text(encoding="utf-8")) or {}
        _d.update(kw)
        _d["at"] = datetime.now().isoformat(timespec="seconds")
        tmp = str(STATE) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as _f:
            _f.write(json.dumps(_d, indent=1))
        os.replace(tmp, str(STATE))
    except Exception:  # noqa: BLE001
        pass


def _prev_steps() -> dict:
    try:
        return (json.loads(STATE.read_text(encoding="utf-8")) or {}).get(
            "steps") or {}
    except Exception:  # noqa: BLE001
        return {}


def _mark(step_id, state, detail=""):
    _record(steps={**_prev_steps(),
                   step_id: {"state": state,
                             "detail": str(detail)[:200]}})


def open_setup(parent) -> None:
    """Modal first-run wizard over the main window."""
    import customtkinter as ctk

    win = ctk.CTkToplevel(parent)
    win.title("Set up JOJO")
    win.transient(parent)
    win.grab_set()
    win.configure(fg_color=CANVAS)
    try:
        win.attributes("-topmost", True)
    except Exception:  # noqa: BLE001
        pass

    idx = {"i": 0}
    pills = {}
    entries = {}

    def _fit():
        """Size the modal to the step it is showing.

        A fixed height left a 140px hole in the card on single-field steps,
        which is the first thing a buyer sees. Width stays put so the window
        does not wander when the height changes.

        Tk reports requested pixels already scaled for the display, while
        CTk.geometry() scales whatever it is handed, so the value has to be
        divided back out first. Feeding it straight through made the window
        25% too tall on this machine.
        """
        try:
            win.update_idletasks()
            try:
                _sf = ctk.ScalingTracker.get_window_dpi_scaling(win) or 1.0
            except Exception:  # noqa: BLE001
                _sf = 1.0
            _h = int(round(win.winfo_reqheight() / float(_sf)))
            _avail = int(round(win.winfo_screenheight() / float(_sf))) - 90
            win.geometry("560x%d" % max(430, min(_h, _avail)))
        except Exception:  # noqa: BLE001
            pass

    head = ctk.CTkFrame(win, fg_color="transparent")
    head.pack(fill="x", padx=S_24, pady=(S_20, 0))
    kicker = ctk.CTkLabel(head, text="", font=FONT_SMALL,
                          text_color=_MUTED, anchor="w")
    kicker.pack(side="left")
    bar = ctk.CTkProgressBar(head, width=150, height=4,
                             progress_color=_ACCENT, fg_color=RAISED)
    bar.pack(side="right")
    bar.set(0.2)

    # The buyer's question at any step is "where do I even get this?" — the
    # answer is a printed guide inside the product, not a wiki they have to
    # find. Offline file, opens in the browser, works on a plane.
    def _open_sop():
        try:
            import webbrowser
            doc = (Path(__file__).resolve().parent / "docs" / "KEYS_SOP.html")
            if doc.exists():
                webbrowser.open(doc.as_uri())
            else:
                _say("The key guide is missing from this copy: "
                     "docs/KEYS_SOP.html", "bad")
        except Exception:  # noqa: BLE001
            pass

    ctk.CTkButton(head, text="How to get a key", width=132, height=H_SM,
                  fg_color="transparent", hover_color=HOVER,
                  border_width=1, border_color=_BORDER, text_color=_ACCENT,
                  font=FONT_SMALL,
                  command=_open_sop).pack(side="right", padx=(0, S_12))

    title = ctk.CTkLabel(win, text="", font=FONT_DISPLAY,
                         text_color=_TEXT, anchor="w")
    title.pack(fill="x", padx=S_24, pady=(S_8, 0))
    why = ctk.CTkLabel(win, text="", font=FONT_BODY,
                       text_color=BODY, anchor="w", wraplength=496,
                       justify="left")
    why.pack(fill="x", padx=S_24, pady=(S_8, 0))
    where = ctk.CTkLabel(win, text="", font=FONT_SMALL,
                         text_color=_MUTED, anchor="w", wraplength=496,
                         justify="left")
    where.pack(fill="x", padx=S_24, pady=(S_8, 0))

    # foot is packed before card on purpose. pack hands out space in call
    # order, so on a short screen the card gives way and Back/Next/Done stay
    # reachable; the other order clips the footer off the bottom of the modal.
    foot = ctk.CTkFrame(win, fg_color="transparent")
    foot.pack(side="bottom", fill="x", padx=S_24, pady=(0, S_20))

    card = ctk.CTkFrame(win, fg_color=_BG, corner_radius=R_MODAL,
                        border_width=1, border_color=_BORDER)
    card.pack(fill="both", expand=True, padx=S_24, pady=(S_16, S_8))
    note = ctk.CTkLabel(foot, text="", font=FONT_SMALL,
                        text_color=_MUTED, anchor="w", wraplength=500,
                        justify="left")
    note.pack(anchor="w", pady=(0, S_8))
    row = ctk.CTkFrame(foot, fg_color="transparent")
    row.pack(fill="x")

    def _say(text, kind="muted"):
        note.configure(text=str(text), text_color={"ok": _OK, "bad": _BAD,
                                                   "muted": _MUTED}[kind])
        _fit()

    def _pill(key, state, detail=""):
        p = pills.get(key)
        if p is None:
            return
        _txt = {True: "works", False: "no", None: "not set"}[state]
        _col = {True: _OK, False: _BAD, None: _MUTED}[state]
        try:
            p.configure(text=_txt, text_color=_col)
            p._jojo_detail = detail
        except Exception:  # noqa: BLE001
            pass

    def _check_key(key, quiet=False):
        label, fn = CHECKS[key]
        _v = entries[key].get().strip() if key in entries else _env(key)
        _save(key, _v)
        if not _v:
            _pill(key, None)
            if not quiet:
                _say(f"No {label.lower()} entered - leave it if you do not "
                     f"need it.", "muted")
            return None
        if not quiet:
            _say(f"Checking {label}...", "muted")
        state, detail = fn()
        _pill(key, state, detail)
        if not quiet:
            _say(detail, "ok" if state is True else
                 ("bad" if state is False else "muted"))
        return state

    def _fields(step, host):
        for _k in (step.get("keys") or []):
            label = CHECKS[_k][0]
            line = ctk.CTkFrame(host, fg_color="transparent")
            line.pack(fill="x", pady=(S_12, 0))
            ctk.CTkLabel(line, text=label, font=FONT_SMALL,
                         text_color=_MUTED, anchor="w").pack(side="left")
            p = ctk.CTkLabel(line, text="not set", font=FONT_SMALL_BOLD,
                             text_color=_MUTED, anchor="e")
            p.pack(side="right")
            pills[_k] = p
            e = ctk.CTkEntry(host, font=FONT_BODY, height=H_LG,
                             fg_color=_FIELD, border_color=_BORDER,
                             text_color=_TEXT, show="*")
            e.pack(fill="x", pady=(S_4, 0))
            e.insert(0, _env(_k))
            entries[_k] = e
            eye = ctk.CTkLabel(line, text="show", font=FONT_CAPTION,
                               text_color=_MUTED, cursor="hand2")
            eye.pack(side="right", padx=(0, S_12))

            def _toggle(_e=e, _eye=eye):
                _hidden = str(_e.cget("show")) == "*"
                _e.configure(show="" if _hidden else "*")
                _eye.configure(text="hide" if _hidden else "show")

            def _tip(_p=p):
                _d = getattr(_p, "_jojo_detail", "")
                if _d:
                    _say(_d, "muted")

            eye.bind("<Button-1>", lambda _ev: _toggle())
            p.bind("<Button-1>", lambda _ev: _tip(p))
            e.bind("<FocusOut>", lambda _ev, k=_k: _check_key(k))
            e.bind("<Return>", lambda _ev, k=_k: _check_key(k))

    def _youtube_buttons(step, host):
        def _pick():
            from tkinter import filedialog
            src = filedialog.askopenfilename(
                parent=win, title="Pick the JSON you downloaded from Google",
                filetypes=[("JSON files", "*.json"), ("All files", "*.*")])
            if not src:
                return
            try:
                from upload_engine import import_secrets
                import_secrets(src)
                _say("Got it. Now press Connect and choose your channel.",
                     "muted")
            except Exception as e:  # noqa: BLE001
                _say(f"That file did not look right: {e}", "bad")

        def _connect():
            import threading

            def _work():
                try:
                    from upload_engine import get_credentials
                    # A person is sitting on this screen and pressed Connect, so
                    # this is one of the two doors allowed to open a browser.
                    get_credentials(timeout=120, force_browser=True)
                    ok, detail = probe_youtube()
                except Exception as e:  # noqa: BLE001
                    ok, detail = False, str(e)
                if ok:
                    _mark(step["id"], "pass", detail)

                def _after():
                    _say(detail, "ok" if ok else "bad")

                try:
                    win.after(0, _after)
                except Exception:  # noqa: BLE001
                    pass

            if not net_ok(force=True):
                _say(OFFLINE, "bad")
                return
            _say("Opening a browser tab - pick your channel and allow "
                 "access.", "muted")
            threading.Thread(target=_work, daemon=True).start()

        ctk.CTkButton(host, text="Choose the Google file you downloaded",
                      command=_pick, height=H_LG, font=FONT_BODY,
                      fg_color=_FIELD,
                      hover_color=HOVER, border_width=1,
                      border_color=_BORDER, text_color=_TEXT,
                      anchor="w").pack(fill="x", pady=(0, S_8))
        ctk.CTkButton(host, text="Connect my channel", command=_connect,
                      height=H_LG, font=FONT_BODY_BOLD,
                      fg_color=PRIMARY,
                      hover_color=PRIMARY_HOVER,
                      text_color=ON_PRIMARY, anchor="w").pack(
            fill="x", pady=(0, S_8))
        ctk.CTkButton(host, text="I already connected - check again",
                      command=lambda: _recheck(step), height=H_MD,
                      font=FONT_SMALL,
                      fg_color="transparent", border_width=1,
                      border_color=_BORDER, text_color=_MUTED,
                      anchor="w").pack(fill="x")

    def _recheck(step):
        ok, detail = step["probe"]()
        _say(detail, "ok" if ok else "bad")
        if ok:
            _mark(step["id"], "pass", detail)

    def _test_all(step):
        for _k in (step.get("keys") or []):
            _check_key(_k, quiet=True)
        ok, detail = step["probe"]()
        _say(detail, "ok" if ok else "bad")
        if ok:
            _mark(step["id"], "pass", detail)

    def draw():
        pills.clear()
        entries.clear()
        for w in card.winfo_children():
            w.destroy()
        _s = STEPS[idx["i"]]
        kicker.configure(text=f"Setting up   step {idx['i'] + 1} of "
                             f"{len(STEPS)}")
        bar.set((idx["i"] + 1) / float(len(STEPS)))
        title.configure(text=_s["title"])
        why.configure(text=_s["why"])
        where.configure(text=_s["hint"])
        _say("", "muted")

        host = ctk.CTkFrame(card, fg_color="transparent")
        host.pack(expand=True, fill="both", padx=S_20, pady=S_20)

        if _s.get("keys"):
            _fields(_s, host)
            ctk.CTkButton(host, text="Check they work",
                          command=lambda: _test_all(_s), height=H_LG,
                          font=FONT_BODY_BOLD,
                          fg_color=PRIMARY, hover_color=PRIMARY_HOVER,
                          text_color=ON_PRIMARY).pack(
                fill="x", pady=(S_20, 0))
        if _s.get("action") == "youtube":
            _youtube_buttons(_s, host)

        ok, detail = False, ""
        try:
            ok, detail = _s["probe"]()
        except Exception:  # noqa: BLE001
            ok = False
        if not net_ok():
            _say(OFFLINE, "bad")
        elif ok:
            _say(detail, "ok")
            for _k in (_s.get("keys") or []):
                _pill(_k, True, detail)
        back.configure(state=("normal" if idx["i"] else "disabled"))
        nxt.configure(text="Done" if idx["i"] == len(STEPS) - 1 else "Next")
        _fit()

    def _next():
        _s = win._jojo_step = STEPS[idx["i"]]
        ok, detail = False, ""
        try:
            ok, detail = _s["probe"]()
        except Exception as e:  # noqa: BLE001
            detail = str(e)
        if idx["i"] < len(STEPS) - 1:
            if ok:
                _mark(_s["id"], "pass", detail)
            idx["i"] += 1
            draw()
            return
        if ok:
            _record(done=datetime.now().isoformat(timespec="seconds"),
                    deferred="")
            _say("You are set. JOJO will write, cut and render on this "
                 "account.", "ok")
            win.after(1400, win.destroy)
            return
        _p = pending_steps()
        if not _p:
            _record(done=datetime.now().isoformat(timespec="seconds"),
                    deferred="")
            win.destroy()
            return
        _record(deferred=_fingerprint(_p))
        _say(f"{_s['title']} is not working yet: {detail}", "bad")

    def _later():
        _p = [s for s in STEPS if s.get("required")]
        if _p:
            _record(deferred=_fingerprint(_p))
        win.destroy()

    back = ctk.CTkButton(row, text="Back", width=84, height=H_MD,
                         font=FONT_SMALL,
                         fg_color="transparent", border_width=1,
                         border_color=_BORDER, text_color=_MUTED,
                         command=lambda: (idx.__set__("i", max(
                             0, idx["i"] - 1)), draw()))
    back.pack(side="left")
    ctk.CTkButton(row, text="Finish later", width=96, height=H_MD,
                  font=FONT_SMALL,
                  fg_color="transparent", border_width=1,
                  border_color=_BORDER, text_color=_MUTED,
                  command=_later).pack(side="right", padx=(S_8, 0))
    nxt = ctk.CTkButton(row, text="Next", width=96, height=H_MD,
                        font=FONT_BODY_BOLD,
                        fg_color=PRIMARY, hover_color=PRIMARY_HOVER,
                        text_color=ON_PRIMARY, command=_next)
    nxt.pack(side="right")
    draw()


def maybe_open(parent) -> None:
    """Called right after the main window builds. Opens the wizard only on a
    copy that genuinely cannot ship yet, and never blocks the window."""
    try:
        if not setup_needed():
            return
        parent.after(700, lambda: open_setup(parent))
    except Exception:  # noqa: BLE001
        pass
