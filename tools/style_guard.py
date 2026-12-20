"""Style guard: the visual system is only real if the build refuses to let it
drift. Fails (exit 1) when a UI file reaches past theme.py for a value.

    python tools/style_guard.py

What it catches, and why each rule exists:
  * a literal colour    -> theme.py owns colour; a literal is invisible to
                           every future palette change
  * a deprecated alias  -> aliases exist so old code runs, not so new code
                           can keep using the old name
  * an off-scale pad    -> the 4pt grid is the whole reason two cards side by
                           side read as one system
  * an off-scale radius -> same, for corners
  * a hand-built font   -> the type scale is 6 levels; a 9px one-off is noise
  * an emoji in UI text -> Tk renders them as tofu, and they are not a brand
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import theme  # noqa: E402

# The Tk product. launcher.py serves its own HTML/CSS and is checked for
# emoji only until its stylesheet is generated from theme.css_vars().
STRICT = ["app.py", "first_run.py"]
LOOSE = ["launcher.py"]

SPACE_OK = {0, theme.S_2, theme.S_4, theme.S_8, theme.S_12, theme.S_16,
            theme.S_20, theme.S_24, theme.S_32, theme.S_40}
RADIUS_OK = {0, theme.R_CTRL, theme.R_CARD, theme.R_MODAL, theme.R_PILL}

RE_HEX = re.compile(r"#[0-9A-Fa-f]{6}\b|#[0-9A-Fa-f]{3}\b")
RE_EMOJI = re.compile(
    r"[\U0001F000-\U0001FAFF\U0001F900-\U0001F9FF\u2600-\u27BF"
    r"\u2B00-\u2BFF\uFE0F\u200d]")
RE_FONT = re.compile(r"ctk\.CTkFont\(|font=\(\"|font=\('")
RE_ALIAS = re.compile(r"\b(" + "|".join(sorted(theme.ALIASES)) + r")\b")
RE_PAD = re.compile(r"\b(?:padx|pady)=(\([^()]*\)|[^\s,)]+)")
RE_RADIUS = re.compile(r"\bcorner_radius=([0-9]+)\b")


def _check(path):
    """Return a list of 'file:line: rule — detail' breaches."""
    full = os.path.join(ROOT, path)
    if not os.path.exists(full):
        return []
    out = []
    text = io.open(full, encoding="utf-8").read()
    for num, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        where = f"{path}:{num}"
        if RE_EMOJI.search(line):
            out.append(f"{where} emoji — {stripped[:70]}")
        if path not in STRICT:
            continue
        m = RE_HEX.search(line)
        if m:
            out.append(f"{where} literal colour {m.group(0)!r}")
        m = RE_ALIAS.search(line)
        if m:
            out.append(f"{where} deprecated alias {m.group(1)} — use the "
                       f"token it points at")
        m = RE_FONT.search(line)
        if m:
            out.append(f"{where} hand-built font — use a FONT_* token")
        for m in RE_PAD.finditer(line):
            for part in m.group(1).strip("()").split(","):
                part = part.strip()
                if not part.isdigit() and not (
                        part.startswith("-") and part[1:].isdigit()):
                    continue  # a token or a conditional, not a typed number
                n = int(part)
                if n not in SPACE_OK:
                    out.append(f"{where} off-grid pad {n} — nearest is "
                               f"{'S_4' if abs(n) < 6 else 'S_8'}")
        for m in RE_RADIUS.finditer(line):
            if int(m.group(1)) not in RADIUS_OK:
                out.append(f"{where} off-scale radius {m.group(1)}")
    return out


def main():
    breaches = []
    for path in STRICT + LOOSE:
        breaches.extend(_check(path))
    if not breaches:
        print(f"style guard: clean ({len(STRICT + LOOSE)} files, "
              f"{sum(1 for p in STRICT + LOOSE if os.path.exists(os.path.join(ROOT, p)))} found)")
        return 0
    print(f"style guard: {len(breaches)} breach(es)\n")
    for b in breaches:
        print("  " + b)
    print("\ntheme.py is the only place a colour, size or radius is written.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
