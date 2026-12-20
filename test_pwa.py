"""PWA installability: manifest valid, icons decode at right sizes,
pages carry install tags. Offline-safe (no quota). Run: python test_pwa.py
"""
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, detail[:100])
    if not cond:
        fails.append(name)


from launcher import _pwa_manifest, _JARVIS_PAGE, _PAGE

_m = _pwa_manifest()
check("manifest name", _m.get("short_name") == "JOJO")
check("manifest start", _m.get("start_url") == "/jarvis/")
check("manifest display", _m.get("display") == "standalone")
check("manifest icons", len(_m.get("icons", [])) == 2)

from PIL import Image
for _f, _size in (("assets/pwa/icon-192.png", (192, 192)),
                  ("assets/pwa/icon-512.png", (512, 512)),
                  ("assets/pwa/apple-touch-icon.png", (180, 180))):
    try:
        _im = Image.open(_f)
        check(f"{_f} {_size}", _im.size == _size, str(_im.size))
    except Exception as e:  # noqa: BLE001
        check(f"{_f} present", False, str(e)[:80])

check("panel has manifest link", 'rel=manifest' in _JARVIS_PAGE)
check("panel has theme color", 'theme-color' in _JARVIS_PAGE)
check("panel has touch icon", 'apple-touch-icon' in _JARVIS_PAGE)
check("panel has install hint", 'Add to Home screen' in _JARVIS_PAGE)
check("home page linked", 'rel=manifest' in _PAGE)

print("FAILURES:", fails if fails else "none — PWA holds")
sys.exit(1 if fails else 0)
