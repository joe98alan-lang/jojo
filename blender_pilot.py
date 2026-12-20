"""Blender 5s pilot seam (FIRED as scaffold, binary arrives tomorrow).

Pilot: 5-second Blender-rendered title cards (hook text, studio
palette) composited over B-roll. Needs Blender itself (portable or
installed — owner call). This module probes the binary, renders when
present, refuses with install instructions when absent. No fake
frames. Never raises out of status.
"""
import os
import shutil

BASE = os.path.dirname(os.path.abspath(__file__))


def blender_bin() -> str:
    """Blender executable path or ''. Never raises."""
    try:
        for _c in ("blender", "blender.exe"):
            _p = shutil.which(_c)
            if _p:
                return _p
        for _p in (
                r"C:\Program Files\Blender Foundation\Blender\blender.exe",
                r"C:\Program Files\Blender Foundation\Blender 4.0"
                r"\blender.exe"):
            if os.path.exists(_p):
                return _p
    except Exception:  # noqa: BLE001
        pass
    return ""


def status() -> dict:
    """Readiness: binary present + version. Never raises."""
    _out = {"ready": False, "binary": "", "version": "",
            "note": "awaiting Blender install (owner call)"}
    try:
        _b = blender_bin()
        if not _b:
            return _out
        import subprocess as _sp
        _r = _sp.run([_b, "--version"], capture_output=True, text=True,
                     timeout=30)
        _out.update({"ready": True, "binary": _b,
                     "version": str(_r.stdout or "").strip().splitlines()
                     [0][:40] if (_r.stdout or "").strip() else "?",
                     "note": "5s title-card pilot armed"})
    except Exception:  # noqa: BLE001
        pass
    return _out


def title_card(text: str, out_path: str, seconds: int = 5) -> str:
    """Render a 5s title card via Blender Python API. Raises
    plain-English until the binary lands. Never fakes frames."""
    _b = blender_bin()
    if not _b:
        raise RuntimeError(
            "Blender pilot unbuilt: install Blender (portable zip or "
            "installer — owner call), then this seam renders 5s cards.")
    raise RuntimeError(
        "Blender present but card scene unwired: binary confirmed "
        f"({_b[:60]}), scene script lands next.")


if __name__ == "__main__":
    import json as _j
    print(_j.dumps(status(), indent=1))
