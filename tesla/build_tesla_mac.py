"""Build the Mac side of the Tesla edition: a real .dmg a buyer drags to
Applications.

Two halves, because two machines can do different things:

    python tesla/build_tesla_mac.py      HERE (Windows or Mac): screen the
                                         payload for secrets, prove every
                                         import ships, stage the buyer files,
                                         write the Mac build script.

    bash "Make DMG.command"              ON THE MAC: assemble
                                         "JOJO Studio.app", convert the icon,
                                         ad-hoc sign it, and wrap it in a
                                         .dmg with hdiutil.

Why the split is honest: iconutil, codesign and hdiutil exist only on macOS.
Anyone claiming to produce a .dmg from Windows is shipping a zip with a
renamed extension. What this script does guarantee is the part that can be
verified here — the payload is the same file set the Windows Tesla installs,
secret-screened and import-checked by the same functions, so the two
installers can never drift apart.

Output: tesla/dist/JOJO-Studio-mac-<version>/
    payload/                     the buyer's files (screened)
    Make DMG.command             run this on a Mac
    READ ME - build the DMG.txt
"""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_tesla as BT  # noqa: E402  (same screening, same allowlist)
from sync_portable import SYNC_FILES  # noqa: E402
from ship_guard import (RECEIPT_FILE, VERSION_STAMP_FILE, ShipGuardError,
                        assert_receipt_current, stamp_portable)  # noqa: E402

TESLA = BASE / "tesla"
STAGE = TESLA / "build" / "mac-payload"
DIST = TESLA / "dist"
OUT_NAME = "JOJO-Studio-mac-" + BT.VERSION

# The Mac app needs its own entry points; the Windows .bat files would be
# dead weight inside a .dmg (and a .command inside a Windows .exe is worse).
MAC_ONLY = ["0 - Setup (run me first).sh", "1 - Start Studio.command",
            "README_MAC.txt"]
WIN_ONLY = ["0 - START JOJO Studio.bat", "1 - First Time Setup.bat"]

DMG_SCRIPT = r'''#!/bin/bash
# JOJO Studio - macOS installer builder. Run it from this folder:
#     bash "Make DMG.command"
# (bash, not double-click: a copy that crossed from Windows arrives without
# the executable bit, and asking a buyer to chmod one file is one ask too
# many. Double-click works after the first successful run.)
set -e
cd "$(dirname "$0")"

VERSION="__VERSION__"
APP_NAME="JOJO Studio"
BUNDLE="com.jojostudio.app"
WORK="dmg-work"
DMG="JOJO-Studio-$VERSION.dmg"

say() { printf '\n\033[1;38;5;208m%s\033[0m\n' "$1"; }
die() { echo; echo "STOP: $1"; exit 1; }

[ "$(uname)" = "Darwin" ] || die "This builds a Mac installer. Run it on a Mac."
command -v hdiutil >/dev/null 2>&1 || die "hdiutil is missing - this is macOS, so something is very wrong."
[ -d payload ] || die "No payload/ folder next to this script. Run: python tesla/build_tesla_mac.py"
[ -f payload/app.py ] || die "payload has no app.py - the staging step did not finish."

# The DMG is an installer build entry point too. Re-run the canonical suite
# from the staged payload before rm/mkdir/cp/hdiutil can mutate anything.
PY=""
for c in /opt/homebrew/bin/python3 /usr/local/bin/python3 python3; do
  if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
done
[ -n "$PY" ] || die "Python 3 is missing - the canonical suite cannot run."
OVERRIDE=""
if [ "$#" -gt 0 ]; then
  [ "$1" = "--owner-red-override" ] && [ "$#" -eq 2 ] \
    || die "Usage: bash 'Make DMG.command' [--owner-red-override I_ACCEPT_RED_SUITE]"
  OVERRIDE="$2"
fi
say "0/6  canonical suite guard"
"$PY" -c 'import sys; from pathlib import Path; sys.path.insert(0, str(Path("payload").resolve())); from ship_guard import require_green_suite, stamp_portable; receipt = require_green_suite("tesla/Make DMG.command", owner_override=(sys.argv[2] or None), version=sys.argv[1], pre_deploy=True); stamp_portable(Path("payload"), receipt, version=sys.argv[1])' "$VERSION" "$OVERRIDE"

say "1/6  clean slate"
rm -rf "$WORK"
rm -f "$DMG"
mkdir -p "$WORK"

say "2/6  app bundle"
APP="$WORK/$APP_NAME.app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>$APP_NAME</string>
  <key>CFBundleDisplayName</key><string>$APP_NAME</string>
  <key>CFBundleExecutable</key><string>jojo-studio</string>
  <key>CFBundleIdentifier</key><string>$BUNDLE</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>$VERSION</string>
  <key>CFBundleVersion</key><string>$VERSION</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>LSApplicationCategoryType</key><string>public.app-category.video</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSHumanReadableCopyright</key><string>JOJO Studio</string>
</dict>
</plist>
PLIST
cat > "$APP/Contents/PkgInfo" <<<"APPL????"

# The launcher is the whole product experience, so it is written here in
# plain words. It never runs the app out of the disk image: a quarantined
# bundle copied from a DMG gets randomly relocated by macOS (App
# Translocation) and cannot write its own folder, which would look like the
# app is broken. First launch copies the studio to ~/JOJO-Studio and runs
# from there - the same folder the portable copies use.
cat > "$APP/Contents/MacOS/jojo-studio" <<'LAUNCH'
#!/bin/bash
BIN="$(cd "$(dirname "$0")" && pwd)"
RES="$BIN/../Resources/app"
HOME_APP="$HOME/JOJO-Studio"

if [ ! -f "$HOME_APP/app.py" ]; then
  mkdir -p "$HOME_APP"
  cp -R "$RES/." "$HOME_APP/" || { echo "Could not copy the studio to $HOME_APP"; exit 1; }
  xattr -dr com.apple.quarantine "$HOME_APP" 2>/dev/null || true
fi

PY=""
for c in /opt/homebrew/bin/python3 /usr/local/bin/python3 python3; do
  if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then
  echo "JOJO needs Python. Opening Setup in Terminal - it installs it for you."
  chmod +x "$HOME_APP/0 - Setup (run me first).sh" 2>/dev/null || true
  open -a Terminal "$HOME_APP/0 - Setup (run me first).sh"
  exit 0
fi

if ! "$PY" -c "import PySide6" >/dev/null 2>&1; then
  echo "First run: JOJO is installing its packages. Terminal will show it."
  echo "When Setup prints its result line, open JOJO Studio again."
  chmod +x "$HOME_APP/0 - Setup (run me first).sh" 2>/dev/null || true
  open -a Terminal "$HOME_APP/0 - Setup (run me first).sh"
  exit 0
fi

# Homebrew keeps ffmpeg in its own folder. A bundle launched from Finder does
# not always carry that folder on PATH, and a studio that cannot find ffmpeg
# opens fine and then cannot render - which reads as a broken app, not as a
# short PATH. Put both known prefixes in front of the app, silently.
for p in /opt/homebrew/bin /usr/local/bin; do
  case ":$PATH:" in *":$p:"*) ;; *) [ -d "$p" ] && PATH="$p:$PATH";; esac
done
export PATH

cd "$HOME_APP" || exit 1
exec "$PY" app.py
LAUNCH
chmod +x "$APP/Contents/MacOS/jojo-studio"

say "3/6  icon"
ICON_SRC="payload/assets/icon_neon.png"
if [ -f "$ICON_SRC" ] && command -v iconutil >/dev/null 2>&1; then
  IC="$WORK/AppIcon.iconset"
  mkdir -p "$IC"
  for s in 16 32 128 256 512; do
    sips -z "$s" "$s" "$ICON_SRC" --out "$IC/icon_${s}x${s}.png" >/dev/null 2>&1 || true
    d=$((s * 2))
    sips -z "$d" "$d" "$ICON_SRC" --out "$IC/icon_${s}x${s}@2x.png" >/dev/null 2>&1 || true
  done
  iconutil -c icns "$IC" -o "$APP/Contents/Resources/AppIcon.icns" 2>/dev/null \
    || echo "  (icon skipped - the app keeps the generic icon; nothing else changes)"
else
  echo "  (no icon source or no iconutil - generic icon)"
fi

say "4/6  payload into the bundle"
mkdir -p "$APP/Contents/Resources/app"
cp -R payload/. "$APP/Contents/Resources/app/"
N=$(find "$APP/Contents/Resources/app" -type f | wc -l | tr -d ' ')
echo "  $N files inside the app"

say "5/6  ad-hoc signature (free, no developer account)"
if command -v codesign >/dev/null 2>&1; then
  codesign --force --deep --sign - "$APP" >/dev/null 2>&1 \
    && echo "  signed" || echo "  (skipped - buyers still right-click > Open once)"
fi

say "6/6  disk image"
ROOT="$WORK/dmg-root"
mkdir -p "$ROOT"
cp -R "$APP" "$ROOT/"
ln -s /Applications "$ROOT/Applications"
hdiutil create -volname "$APP_NAME" -srcfolder "$ROOT" -ov -format UDZO "$DMG" >/dev/null

MP=$(hdiutil attach -nobrowse -readonly "$DMG" | awk -F'\t' '/\/Volumes\//{print $NF; exit}')
[ -n "$MP" ] || die "the image would not mount"
[ -d "$MP/$APP_NAME.app" ] || die "mounted, but the app is not inside it"
[ -x "$MP/$APP_NAME.app/Contents/MacOS/jojo-studio" ] || die "the launcher is not executable inside the image"
hdiutil detach "$MP" >/dev/null
SIZE=$(du -h "$DMG" | cut -f1)
echo
echo "BUILT: $(pwd)/$DMG   ($SIZE)"
echo "CHECKSUM: $(shasum -a 256 "$DMG" | cut -d' ' -f1)"
echo
echo "To test it yourself: double-click the dmg, drag JOJO Studio into"
echo "Applications, open it once with right-click > Open."

'''

README = """JOJO STUDIO - how to make the .dmg (macOS)

Everything in this folder was screened for secrets and import-checked on
Windows, with the same code that builds the Windows installer. The .dmg
itself must be assembled on a Mac: iconutil, codesign and hdiutil are
macOS programs and no Windows tool can honestly replace them.

On the Mac
  1. Copy this whole folder to the Mac (AirDrop, USB, iCloud Drive).
  2. Open Terminal (Cmd+Space, type Terminal).
  3. Type:  bash
     then a space, then drag "Make DMG.command" into the Terminal window,
     then press Enter.
  4. It prints BUILT with the path to JOJO-Studio-{version}.dmg and a
     checksum. That file is the product.

Give that .dmg to a buyer. They double-click it, drag JOJO Studio onto
Applications, and right-click > Open the first time (macOS asks that for
any app not bought through the App Store - it costs nothing and takes one
click). First launch copies the studio to ~/JOJO-Studio and, if the
packages are missing, opens Setup in Terminal once.

To rebuild after any code change
  python tesla/build_tesla_mac.py
That re-screens and re-stages everything from the master copy.
"""


def stage(pairs, receipt):
    """Copy the screened payload into the Mac staging folder."""
    if (not receipt or receipt.get("verdict") not in ("green", "override")
            or not receipt.get("receipt_sha256")):
        BT.fail("Mac staging requires a receipted green/owner-override suite")
    assert_receipt_current(receipt)
    if STAGE.exists():
        shutil.rmtree(str(STAGE))
    STAGE.mkdir(parents=True)
    n = 0
    for src, rel in pairs:
        top = rel.split("/")[0]
        if top in WIN_ONLY:
            continue
        dst = STAGE / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(src), str(dst))
        n += 1
    for rel in MAC_ONLY:
        src = BASE / rel
        if not src.exists():
            BT.fail("Mac launcher missing from master: " + rel)
        shutil.copy2(str(src), str(STAGE / rel))
        n += 1
    stamp_portable(STAGE, receipt, version=BT.VERSION)
    return n


def write_scripts(receipt):
    assert_receipt_current(receipt)
    out = DIST / OUT_NAME
    if out.exists():
        shutil.rmtree(str(out))
    out.mkdir(parents=True)
    shutil.copytree(str(STAGE), str(out / "payload"))
    script = DMG_SCRIPT.replace("__VERSION__", BT.VERSION)
    (out / "Make DMG.command").write_text(script, encoding="utf-8",
                                          newline="\n")
    (out / "READ ME - build the DMG.txt").write_text(
        README.replace("{version}", BT.VERSION), encoding="utf-8")
    return out


def bash_check(script_path):
    """Syntax-check the Mac script with the bash that ships with Git on
    Windows. It cannot run macOS binaries, but it can prove the script is a
    well-formed program instead of a wish."""
    bash = shutil.which("bash")
    if not bash:
        print("NOTE: no bash on this machine - the Mac script was not parsed.")
        return True
    r = subprocess.run([bash, "-n", str(script_path)], capture_output=True,
                       text=True)
    if r.returncode != 0:
        BT.fail("Make DMG.command does not parse:\n" + (r.stderr or ""))
    print("Mac build script: parsed clean by bash -n")
    return True


def plist_check(out):
    """The Info.plist is generated by the Mac script, not by this build, so
    check the template instead: every key the Finder needs must be present
    in the text."""
    txt = (out / "Make DMG.command").read_text(encoding="utf-8",
                                               errors="ignore")
    need = ["CFBundleExecutable", "CFBundleIdentifier", "CFBundleName",
            "CFBundleShortVersionString", "CFBundleIconFile",
            "NSHighResolutionCapable", "LSMinimumSystemVersion",
            "hdiutil create", "iconutil", "codesign --force",
            "hdiutil attach", "hdiutil detach", "Applications"]
    missing = [k for k in need if k not in txt]
    if missing:
        BT.fail("Mac script lost its own parts: " + ", ".join(missing))
    print("Mac build script: bundle, icon, sign, mount and verify steps all "
          "present")


def payload_check(payload):
    """Prove the payload is a Mac payload, not a Windows folder renamed.

    Takes the payload folder itself, not the build folder: the owner's keyed
    copy (build_tesla_mac_personal.py) keeps the same rules and the same
    answer, but its studio files sit at the top of its own folder because he
    double-clicks them there instead of installing them from a .dmg.

    Three ways this fails silently on a buyer's machine: a .py that does not
    compile ships a blank window; a CRLF shell script dies on bash with
    `$'\\r': command not found` (Windows editors add it on every save); and a
    .bat carried across confuses a buyer who cannot run it.
    """
    bad = []
    n_py = n_sh = 0
    for p in sorted(payload.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(payload).as_posix()
        if p.suffix.lower() in (".bat", ".cmd", ".exe", ".dll", ".ps1"):
            bad.append("Windows-only file shipped: " + rel)
            continue
        if p.suffix == ".py":
            n_py += 1
            try:
                compile(p.read_text(encoding="utf-8", errors="replace"),
                        rel, "exec")
            except SyntaxError as e:
                bad.append("%s does not compile: line %s %s"
                           % (rel, e.lineno, e.msg))
            continue
        if p.suffix in (".sh", ".command"):
            n_sh += 1
            b = p.read_bytes()
            if b"\r\n" in b:
                bad.append(rel + " has CRLF line endings -- bash on macOS "
                                "cannot run it")
            if b.startswith(b"\xef\xbb\xbf"):
                bad.append(rel + " starts with a BOM -- the shebang is dead")
            if not b.startswith(b"#!"):
                bad.append(rel + " has no shebang line")
    print("Mac payload: %d .py compiled, %d shell scripts LF-clean, "
          "no Windows binaries" % (n_py, n_sh))
    if bad:
        for line in bad:
            print("  FAIL: " + line)
        BT.fail("the Mac payload is not Mac-clean (%d problems)" % len(bad))


def _main(argv=None):
    ap = argparse.ArgumentParser()
    BT.add_owner_override_argument(ap)
    a = ap.parse_args(argv)
    print("JOJO Tesla - macOS edition " + BT.VERSION)
    try:
        receipt = BT.require_green_suite(
            "tesla/build_tesla_mac.py", base=BASE, pre_deploy=True,
            owner_override=a.owner_red_override, version=BT.VERSION)
    except BT.ShipGuardError as exc:
        print("MAC BUILD REFUSED: " + str(exc), file=sys.stderr)
        return 1
    if Path(BT.BASE).resolve() != BASE.resolve():
        raise ShipGuardError("Mac guard and imported payload builder are different trees")
    pairs = BT.collect()
    print("payload: " + str(len(pairs)) + " files allowed by the master "
          "allowlist")
    BT.screen(pairs)
    BT.check_imports(pairs)
    BT.check_docs(pairs)
    n = stage(pairs, receipt)
    print("staged for Mac: " + str(n) + " copies (Windows .bat launchers "
          "left out)")
    # Count what is on the disk, not what the loop says it wrote. Three of the
    # Mac-only launchers are also in the master allowlist, so a copy counter
    # always came out three higher than the folder and the arithmetic check
    # built on it could not fail -- the number it printed meant nothing.
    on_disk = {p.relative_to(STAGE).as_posix() for p in STAGE.rglob("*")
               if p.is_file()}
    want = {rel for _src, rel in pairs if rel.split("/")[0] not in WIN_ONLY}
    want |= set(MAC_ONLY)
    want.add(VERSION_STAMP_FILE)
    want.add(RECEIPT_FILE)
    lost = sorted(want - on_disk)
    extra = sorted(on_disk - want)
    if lost or extra:
        for name in lost:
            print("  MISSING from the Mac payload: " + name)
        for name in extra:
            print("  NOT in the allowlist but present: " + name)
        BT.fail("the Mac payload is " + str(len(on_disk)) + " files, "
                "expected " + str(len(want)))
    print("Mac payload on disk: " + str(len(on_disk)) + " files, exactly the "
          "allowlist minus the Windows launchers plus its guard/version stamp")
    out = write_scripts(receipt)
    bash_check(out / "Make DMG.command")
    plist_check(out)
    payload_check(out / "payload")
    print()
    print("READY: " + str(out))
    print("  payload/                     " + str(len(on_disk)) +
          " buyer-safe files")
    print("  Make DMG.command             run on a Mac: bash \"Make DMG.command\"")
    print("  READ ME - build the DMG.txt")
    print()
    print("Nothing here contains a key: the screen step would have stopped "
          "the build.")
    return 0


def main(argv=None):
    try:
        return _main(argv)
    except ShipGuardError as exc:
        print("MAC BUILD REFUSED: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
