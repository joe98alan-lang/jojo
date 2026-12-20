"""Miora pilot seam (FIRED as scaffold, fuel arrives tomorrow).

Miora = AI video/image API (owner signs up: free 1000 credits, 90-day
clock starts at signup). This module is the integration point: status
reports readiness, generate() refuses honestly until MIORA_API_KEY
lands. No fake capability, no hardcoded endpoints — the key + the
owner's signup unlock it, then this seam grows the client. Never
raises out of status (generate raises plain-English to stop leaks).
"""
import os

BASE = os.path.dirname(os.path.abspath(__file__))
CREDITS_TOTAL = 1000


def api_key() -> str:
    """MIORA_API_KEY from env (never printed)."""
    try:
        return (os.getenv("MIORA_API_KEY", "") or "").strip()
    except Exception:  # noqa: BLE001
        return ""


def status() -> dict:
    """Readiness: key present, credits file, clock. Never raises."""
    _out = {"ready": False, "key": False, "credits_left": None,
            "clock": "", "note": "awaiting owner signup (free 1000)"}
    try:
        import json as _js
        if api_key():
            _out["key"] = True
        _cp = os.path.join(BASE, "output", ".miora.json")
        if os.path.exists(_cp):
            try:
                _d = _js.loads(open(_cp, encoding="utf-8").read()) or {}
                _out["credits_left"] = _d.get("credits_left",
                                              CREDITS_TOTAL)
                _out["clock"] = str(_d.get("started", ""))
                _out["ready"] = bool(_out["key"])
                if _out["ready"]:
                    _out["note"] = "fueled — 10-clip pilot armed"
            except Exception:  # noqa: BLE001
                pass
        return _out
    except Exception:  # noqa: BLE001
        return _out


def generate(prompt: str, seconds: int = 5) -> str:
    """Pilot clip (10-clip program when fueled). Raises plain-English
    until the key lands — callers PARK, never fake."""
    if not api_key():
        raise RuntimeError(
            "Miora pilot unfueled: owner signup + MIORA_API_KEY first "
            "(free 1000 credits, 90-day clock). Seam ready, fuel owed.")
    raise RuntimeError(
        "Miora client unwired: key present, API client lands next "
        "(endpoint + auth shape confirmed at signup).")


if __name__ == "__main__":
    import json as _j
    print(_j.dumps(status(), indent=1))
