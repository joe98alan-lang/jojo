"""Regenerate THIRD-PARTY-NOTICES from the interpreter that will run the app.

The file used to be typed by hand. It said "all permissive, no copyleft
ships" while two LGPL-3 packages sat in requirements.txt, and it listed
packages the shipped code never imports. A notice nobody can re-derive is a
claim, not a notice: this script re-derives it, and it refuses to write the
permissive sentence when something copyleft is present.
"""
import re
import sys
from importlib.metadata import PackageNotFoundError
from importlib.metadata import metadata as distmeta
from importlib.metadata import version as distver
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "THIRD-PARTY-NOTICES"
REQ = ROOT / "requirements.txt"

# Names in requirements.txt that are not distribution names on PyPI.
ALIASES = {"Pillow": "pillow", "python-dotenv": "python-dotenv"}

# A dependency that arrives as a binary the wheel itself carries, so the
# licence question is about the build, not the Python glue.
BINARY_PINS = {
    "imageio-ffmpeg": (
        "pulls a static FFmpeg build at install time (88 MB, NOT packed in "
        "the JOJO installer). FFmpeg is LGPLv3+/GPLv2+ depending on the "
        "configure flags of that build; the obligation to publish or permit "
        "relinking sits with the wheel publisher, and a buyer always gets a "
        "replaceable pip package."),
    "kokoro-onnx": (
        "downloads its voice model the first time a local voice is used. The "
        "model, not this package, carries the voice licence."),
    "faster-whisper": (
        "uses Whisper tiny/base/small weights for offline Clips transcription. "
        "JOJO only loads an existing cache and never downloads a model."),
}

# Everything the app bundles that is not Python. Each path must exist, or the
# build stops.
ASSETS = [
    ("assets/fonts/Anton-Regular.ttf",
     "SIL Open Font License 1.1 (text: assets/fonts/OFL-Anton.txt, shipped)"),
    ("assets/app.ico", "made for this product"),
    ("assets/icon_neon.png", "made for this product"),
    ("assets/icon_red.png", "made for this product"),
    ("assets/cv/haarcascade_frontalface_default.xml",
     "BSD-3-Clause (OpenCV face cascade)"),
    ("assets/audio/music.json",
     "every bed is synthesized in-app by create_placeholder_audio: no third "
     "party recording, no PRO, nothing to claim"),
    ("assets/pwa/icon-192.png", "made for this product"),
    ("assets/pwa/icon-512.png", "made for this product"),
    ("assets/pwa/apple-touch-icon.png", "made for this product"),
    ("assets/nova-theme.json", "made for this product"),
]

def family(lic):
    """Which copyleft, if any. Order matters: LGPL and AGPL both read as GPL,
    and some packages paste their entire licence text into their own metadata,
    so the words appear no matter which licence it is."""
    # Only the opening of the field names the licence. A pasted GPL-3 text
    # goes on to recommend the AGPL further down, which would misread as AGPL.
    up = " ".join(lic.upper().split())[:400]
    if "AFFERO" in up or "AGPL" in up:
        return "AGPL"
    if "LESSER" in up or "LGPL" in up:
        return "LGPL"
    if "MOZILLA PUBLIC" in up or "MPL" in up:
        return "MPL"
    if "GENERAL PUBLIC LICENSE" in up or re.search(r"\bGPL\b", up):
        return "GPL"
    return None


def present(lic):
    """One readable line per package."""
    flat = " ".join(lic.split())
    if flat.startswith("UNDECLARED"):
        return flat
    fam = family(flat)
    if len(flat) > 90:
        named = {"AGPL": "AGPL-3.0", "LGPL": "LGPL-3.0", "GPL": "GPL-3.0",
                 "MPL": "MPL-2.0"}
        if fam in named:
            return named[fam] + " (its own metadata pastes the whole text)"
        up = flat.upper()
        for probe, label in (("MIT LICENSE", "MIT"),
                             ("APACHE LICENSE", "Apache-2.0"),
                             ("BSD", "BSD"), ("ISC LICENSE", "ISC"),
                             ("ZLIB", "Zlib"), ("UNLICENSE", "Unlicense")):
            if up.startswith(probe):
                return label + " (its own metadata pastes the whole text)"
        return flat[:89] + "…"
    return flat


def applies(line):
    """requirements.txt markers: pyobjus is a macOS-only package and a
    Windows build must not be failed for not having it."""
    if ";" not in line:
        return True
    marker = line.split(";", 1)[1].strip()
    try:
        from packaging.markers import Marker
        return Marker(marker).evaluate()
    except Exception:
        return True


def requirement_lines():
    out = []
    for raw in REQ.read_text(encoding="utf-8").splitlines():
        line = raw.split("#")[0].strip()
        if line:
            out.append(line)
    return out


def requirement_names():
    return [re.split(r"[<>=!;\[\s]", line, maxsplit=1)[0].strip()
            for line in requirement_lines() if applies(line)]


def foreign_names():
    """Names requirements.txt asks for only on another OS. This machine cannot
    speak for their licence, so the file says so instead of staying silent."""
    out = []
    for line in requirement_lines():
        name = re.split(r"[<>=!;\[\s]", line, maxsplit=1)[0].strip()
        if name and not applies(line):
            out.append((name, line.split(";", 1)[1].strip()))
    return out


def licence_of(dist):
    """Whatever the installed metadata actually says, never a guess."""
    try:
        m = distmeta(dist)
    except PackageNotFoundError:
        return None, None
    field = (m.get("License") or "").strip().replace("\n", " ")
    cls = [c.split("::")[-1].strip()
           for c in (m.get_all("Classifier") or []) if "License" in c]
    text = " / ".join([t for t in ([field] + cls) if t])
    expression = m.get("License-Expression")
    if expression and expression.strip():
        text = expression.strip() + (" (" + text + ")" if text else "")
    return distver(dist), (text or "UNDECLARED in its own metadata")


def direct_deps(dist):
    try:
        reqs = distmeta(dist).get_all("Requires-Dist") or []
    except PackageNotFoundError:
        return []
    names = []
    for r in reqs:
        n = re.split(r"[<>=!;\[\s]", r, maxsplit=1)[0].strip()
        if n:
            names.append(n)
    return names


def collect():
    """requirements.txt plus each package's own direct dependencies."""
    found, missing = {}, []
    frontier = requirement_names()
    seen = {n.lower() for n in frontier}
    for depth in (0, 1):
        nxt = []
        for name in frontier:
            dist = ALIASES.get(name, name)
            ver, lic = licence_of(dist)
            if ver is None:
                if depth == 0:
                    missing.append(dist)
                continue
            if lic is None:
                continue
            key = dist.lower()
            if key not in found:
                found[key] = (dist, ver, lic, depth)
            if depth == 0:
                for d in direct_deps(dist):
                    if d.lower() not in seen:
                        seen.add(d.lower())
                        nxt.append(d)
        frontier = nxt
    return found, missing


def main():
    found, missing = collect()
    foreign = foreign_names()
    fam = {k: family(v[2]) for k, v in found.items()}
    hard = sorted(k for k in fam if fam[k] in ("GPL", "AGPL"))
    weak = sorted(k for k in fam if fam[k] in ("LGPL", "MPL"))
    undeclared = sorted(k for k, v in found.items()
                        if v[2].startswith("UNDECLARED"))
    dangling_assets = [p for p, _ in ASSETS if not (ROOT / p).exists()]

    lines = []
    lines.append("JOJO STUDIO - THIRD-PARTY NOTICES")
    lines.append("Generated by tools/notices.py on %s from the packages this "
                 "build installs." % ("macOS" if sys.platform == "darwin"
                                       else "Windows" if sys.platform == "win32"
                                       else sys.platform))
    lines.append("Do not edit by hand: run  python tools/notices.py")
    lines.append("")
    if hard:
        lines.append("GPL/AGPL COMPONENTS PRESENT -- stop and read: these reach "
                     "the program that links them:")
        for k in hard:
            d, v, lic, _ = found[k]
            lines.append("  - %s %s :: %s" % (d, v, present(lic)))
    else:
        lines.append("No GPL or AGPL component: none of what follows obliges JOJO "
                     "Studio to publish its own source.")
    lines.append("")
    if weak:
        lines.append("WEAK-COPYLEFT COMPONENTS (licence text says LGPL or MPL). "
                     "Each is a separate pip package the buyer installs and can "
                     "replace or rebuild, which is exactly what LGPLv3 asks for; "
                     "MPL-2.0 stops at the files it covers:")
        for k in weak:
            d, v, lic, _ = found[k]
            lines.append("  - %s %s :: %s" % (d, v, present(lic)))
    else:
        lines.append("No copyleft component of any kind.")
    lines.append("")
    lines.append("PYTHON PACKAGES (direct dependencies of the ones the app names "
                 "are marked +)")
    order = sorted(found.values(), key=lambda t: (t[3], t[0].lower()))
    for d, v, lic, depth in order:
        lines.append("%s%s %s :: %s" % ("+ " if depth else "  ", d, v,
                                        present(lic)))
        if d.lower() in BINARY_PINS:
            lines.append("     note: " + BINARY_PINS[d.lower()])
    lines.append("")
    lines.append("RUNTIME PULLED IN BY THE BUYER, NOT PACKED HERE")
    lines.append("  Python 3.11 to 3.14 (the buyer installs it) :: PSF licence")
    lines.append("  pip, setuptools, wheel :: MIT / Apache-2.0")
    lines.append("  imageio-ffmpeg's FFmpeg binary :: see the note above; the "
                 "JOJO installer does not contain it")
    lines.append("  YouTube / Google, Gemini, Groq, Pexels, Pixabay, ElevenLabs, "
                 "Dropbox, Meta, Microsoft Edge TTS, Google Text-to-Speech: "
                 "network services called with the buyer's own keys, under each "
                 "service's own terms. No JOJO fee, no JOJO entitlement.")
    lines.append("")
    if foreign:
        lines.append("PACKAGES ANOTHER OPERATING SYSTEM INSTALLS")
        for name, marker in foreign:
            lines.append("  %s (%s): not installed on this machine, so no licence "
                         "is claimed for it here. Re-run tools/notices.py on that "
                         "system before shipping its build." % (name, marker))
        lines.append("")
    lines.append("BUNDLED NON-CODE ASSETS")
    for p, lic in ASSETS:
        lines.append("  %s :: %s" % (p, lic))
    if dangling_assets:
        lines.append("  MISSING FROM THIS BUILD: " + ", ".join(dangling_assets))
    lines.append("")
    lines.append("AI MODELS")
    lines.append("  Kokoro (local voices) :: Apache-2.0 upstream; downloaded on "
                 "first use by kokoro-onnx, not redistributed by JOJO")
    lines.append("  CLIP via transformers :: Apache-2.0 code; weights pulled by "
                 "the buyer's huggingface-hub, not redistributed by JOJO")
    lines.append("  Whisper tiny/base/small via faster-whisper :: MIT model and code; "
                 "weights must already be cached locally, not redistributed by JOJO")
    lines.append("")
    lines.append("Fonts under the SIL Open Font License must travel with the "
                 "licence text: assets/fonts/OFL-Anton.txt is in the installer.")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("notices: %d packages, %d GPL/AGPL, %d weak-copyleft, %d undeclared, "
          "%d other-OS, %d assets"
          % (len(found), len(hard), len(weak), len(undeclared), len(foreign),
             len(ASSETS)))
    rc = 0
    if missing:
        print("FAIL: requirements.txt names that are not installed here: "
              + ", ".join(missing))
        rc = 1
    if dangling_assets:
        print("FAIL: an asset the notices promise is not in the build: "
              + ", ".join(dangling_assets))
        rc = 1
    if undeclared:
        print("WARN: metadata declares no licence, so none is claimed here: "
              + ", ".join(found[k][0] for k in undeclared))
    return rc


if __name__ == "__main__":
    sys.exit(main())
