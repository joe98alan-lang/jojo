#!/bin/bash
# JOJO Studio first-time Mac setup. Double-click is NOT enough for this one:
# open Terminal, drag this file into it, press Enter. One time only.
# Supports macOS 26 Tahoe + 27 Golden Gate, Apple Silicon + Intel.
#
# No `set -e`, on purpose. Every step below is one Homebrew or pip command
# that can legitimately fail on one machine and not another (no network,
# no Apple ID for the Xcode prompt, a brew that refuses to touch its own
# Python). With set -e the first of them killed the script mid-air and the
# owner never reached step 6 -- no .env, no fonts, and a starter file still
# missing its run bit, which is to say an install that could not start,
# reported as a crash with no reason. Now each step answers for itself and
# the script always finishes by saying what is still missing.

cd "$(dirname "$0")" || { echo "Cannot read this folder."; exit 1; }

PROBLEMS=""
say()  { printf '\n\033[1;38;5;208m%s\033[0m\n' "$1"; }
note() { echo "  $1"; }
missing() { PROBLEMS="$PROBLEMS$1
"; }

# Homebrew lives in /opt/homebrew on Apple Silicon, /usr/local on Intel, and
# a double-clicked window does not always carry either on PATH. Put both in
# this shell so the rest of the script -- and the studio afterwards -- finds
# ffmpeg, ffprobe and python3 by name.
for _p in /opt/homebrew/bin /usr/local/bin; do
  case ":$PATH:" in *":$_p:"*) ;; *) [ -d "$_p" ] && PATH="$_p:$PATH";; esac
done
export PATH

if ! command -v brew >/dev/null 2>&1; then
  for _b in /opt/homebrew/bin/brew /usr/local/bin/brew; do
    [ -x "$_b" ] && eval "$("$_b" shellenv)" && break
  done
fi

say "--- first, the number that looks wrong ---"
note "This app arrives as a couple of megabytes, and it is not a broken"
note "download. What ships is JOJO's own code. Python and the packages it"
note "runs on are fetched from the internet below, and they land as roughly"
note "4 GB on this disk. That is what the 5 to 20 minutes are for."

say "--- 0/6 Gatekeeper quarantine (USB copies get flagged) ---"
xattr -dr com.apple.quarantine . 2>/dev/null || true
note "cleared for this folder"

say "--- 1/6 Xcode tools (compiler, may take minutes) ---"
if command -v xcode-select >/dev/null 2>&1 && xcode-select -p >/dev/null 2>&1; then
  note "already installed"
else
  note "a system window may open asking permission - press Install in it"
  xcode-select --install 2>/dev/null || true
  # Not waited for: the panel can sit there while the owner decides, and the
  # rest of setup does not need the compiler, only ffmpeg and pip.
  note "continuing; some packages build from source later"
fi

say "--- 2/6 Homebrew (package manager, Silicon + Intel) ---"
if command -v brew >/dev/null 2>&1; then
  note "already installed ($(brew --version 2>/dev/null | head -1))"
else
  note "installing Homebrew - it asks for your password, type it and press Enter"
  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)" || true
  for _b in /opt/homebrew/bin/brew /usr/local/bin/brew; do
    [ -x "$_b" ] && eval "$("$_b" shellenv)" && break
  done
fi
if command -v brew >/dev/null 2>&1; then
  note "brew is on PATH"
else
  note "STOP HERE FOR THIS PART: no Homebrew, so ffmpeg and the packages cannot be installed."
  missing "Homebrew did not install (no network, or the installer was cancelled). Re-run this script with internet."
fi

say "--- 3/6 Python (3.11 to 3.14; brew's newest is often outside it) ---"
# The band is measured, not guessed. kokoro-onnx and onnxruntime run on 3.14, and the rest of
# requirements.txt refuses 3.10 and older. Homebrew's plain "python3" hands out
# whichever is newest, so on a fresh Mac the obvious interpreter is the one that
# cannot install JOJO -- and a buyer reads that as a broken download.
py_in_band() {
  "$1" -c 'import sys; v=sys.version_info[:2]; sys.exit(0 if v>=(3,11) and v<=(3,14) else 1)' 2>/dev/null
}
pick_py() {
  for _c in "$@"; do
    if command -v "$_c" >/dev/null 2>&1 && py_in_band "$_c"; then
      PYBIN="$_c"
      return 0
    fi
  done
  return 1
}
PYBIN=""
pick_py /opt/homebrew/bin/python3.14 /opt/homebrew/bin/python3.13 \
        /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.11 \
        /usr/local/bin/python3.14 /usr/local/bin/python3.13 \
        /usr/local/bin/python3.12 /usr/local/bin/python3.11 \
        /opt/homebrew/bin/python3 /usr/local/bin/python3 python3 || PYBIN=""
if [ -n "$PYBIN" ]; then
  note "using $PYBIN ($("$PYBIN" --version 2>&1))"
elif command -v brew >/dev/null 2>&1; then
  brew list python@3.14 >/dev/null 2>&1 || brew install python@3.14 || true
  pick_py /opt/homebrew/bin/python3.14 /opt/homebrew/bin/python3.13 \
          /opt/homebrew/bin/python3.12 \
          /opt/homebrew/bin/python3.11 /opt/homebrew/bin/python3 \
          /usr/local/bin/python3 python3 || PYBIN=""
fi
if [ -z "$PYBIN" ]; then
  note "STOP: no Python between 3.11 and 3.14 on this machine."
  note "The studio is a Python program, and the newest build from python.org"
  note "or from brew is too new for its packages. Ask for one of the band:"
  note "  brew install python@3.14"
  missing "No Python 3.11, 3.12, 3.13 or 3.14 found. Run: brew install python@3.14   (or pick 3.14/3.13/3.12/3.11 on python.org) then re-run this script."
else
  if "$PYBIN" -m pip --version >/dev/null 2>&1; then
    note "pip available"
  else
    note "this Python has no pip; asking Homebrew for one"
    command -v brew >/dev/null 2>&1 && brew install python || true
    "$PYBIN" -m ensurepip --upgrade 2>/dev/null || true
  fi
fi

say "--- 4/6 Tkinter (the fallback window; the Qt window needs no Tk) ---"
# customtkinter is imported at launch as the older interface, so its module
# must exist; the Tk binding is only needed if the app is started with
# JOJO_UI=tk. Missing here costs nothing for the normal Qt window.
if "$PYBIN" -c "import tkinter" 2>/dev/null; then
  note "Tkinter OK"
else
  PYV=$("$PYBIN" -c 'import sys;print(f"{sys.version_info.major}.{sys.version_info.minor}")' 2>/dev/null || echo "")
  if command -v brew >/dev/null 2>&1; then
    [ -n "$PYV" ] && brew install "python-tk@$PYV" 2>/dev/null
    brew install tcl-tk 2>/dev/null
  fi
  if "$PYBIN" -c "import tkinter" 2>/dev/null; then
    note "Tkinter OK after install"
  else
    note "Tkinter is still missing. The app opens in its Qt window regardless."
    note "If you meant to use the older window, tell JOJO this line: python3 -m tkinter"
    missing "Tkinter missing (the Qt window works without it; only JOJO_UI=tk would not)."
  fi
fi

say "--- 5/6 ffmpeg + voice engine + Python packages ---"
if command -v ffmpeg >/dev/null 2>&1; then
  note "ffmpeg already there ($(ffmpeg -version 2>/dev/null | head -1 | cut -d' ' -f1-3))"
elif command -v brew >/dev/null 2>&1; then
  brew list ffmpeg >/dev/null 2>&1 || brew install ffmpeg || true
fi
if command -v ffprobe >/dev/null 2>&1; then
  note "ffprobe OK - every video can be measured"
else
  note "NO ffmpeg/ffprobe: the studio can write scripts but cannot render video."
  missing "ffmpeg not installed. Run: brew install ffmpeg   then re-open the studio."
fi
if command -v espeak-ng >/dev/null 2>&1; then
  note "espeak-ng OK (timing aid)"
elif command -v brew >/dev/null 2>&1; then
  brew install espeak-ng 2>/dev/null && note "espeak-ng installed (timing aid)" \
    || { note "espeak-ng skipped - it only paces the voice-over timing"; \
         missing "espeak-ng not installed (small: it paces voice timing only)."; }
fi

if [ -f requirements.txt ]; then
  note "installing the packages in requirements.txt (a few minutes)"
  # Three lanes, in the order that disturbs the machine least. Homebrew's
  # Python can refuse a plain "pip install" and say it is externally
  # managed; --user is the answer it offers, and --break-system-packages is
  # the last one for a machine whose Python insists. Trying only the first
  # was how a fresh Mac setup died at 5/6 with a wall of English about
  # PEP 668 and no hint what to press.
  if "$PYBIN" -m pip install --upgrade pip 2>/dev/null; then
    note "pip itself refreshed"
  else
    note "pip could not refresh itself - continuing with the version installed"
  fi
  if "$PYBIN" -m pip install -r requirements.txt 2>/dev/null; then
    note "packages installed"
  elif "$PYBIN" -m pip install --user -r requirements.txt 2>/dev/null; then
    note "packages installed for this user"
  elif "$PYBIN" -m pip install --user --break-system-packages -r requirements.txt 2>/dev/null; then
    note "packages installed for this user (this Python guards its own folder)"
  else
    note "PACKAGE INSTALL FAILED. The studio will open and say which piece is missing."
    missing "Python packages did not install. Tell JOJO the last error line above."
  fi
  # Prove the two the interface is built from, rather than trusting pip's
  # exit code: a partial install still returns 0 on some wheels.
  for _m in PySide6 customtkinter; do
    if "$PYBIN" -c "import $_m" 2>/dev/null; then
      note "$_m OK"
    else
      note "$_m NOT importable"
      missing "$_m is not importable - the window cannot be built. Tell JOJO this line."
    fi
  done
else
  note "no requirements.txt next to this script - the copy is incomplete"
  missing "requirements.txt is missing from this folder. Copy the whole folder, not just these scripts."
fi

say "--- 6/6 keys + fonts + starter fix (this step always runs) ---"
if [ -f .env ]; then
  note ".env already filled - keeping it"
elif [ -f .env.example ]; then
  cp .env.example .env && note ".env created from the example - open it and paste your keys"
else
  note "no .env.example here; the app asks for keys on first run"
fi
mkdir -p ~/Library/Fonts 2>/dev/null
# Anton is the face the studio ships and the captions are built with; it is
# the free stand-in for Impact, which no Mac has. Counting what actually
# landed keeps the next line honest: a note that says "fonts copied" after
# copying nothing is how a buyer ends up with Helvetica captions and no
# clue why they look nothing like the sample video.
_fonts_done=0
for _f in assets/fonts/Anton-Regular.ttf assets/fonts/impact.ttf; do
  if [ -f "$_f" ]; then
    cp -n "$_f" ~/Library/Fonts/ 2>/dev/null && _fonts_done=$((_fonts_done+1))
  fi
done
if [ "$_fonts_done" -gt 0 ]; then
  note "caption font installed ($_fonts_done face(s) into ~/Library/Fonts)"
else
  note "no caption font found in this folder - the studio falls back to a Mac face"
fi
# The starter must be executable for double-click. macOS strips that bit
# on USB/zip copies, so setup repairs it here (this script itself already
# runs, so it can fix its sibling).
chmod +x "1 - Start Studio.command" 2>/dev/null || true
[ -x "1 - Start Studio.command" ] && note "starter is double-clickable" \
  || missing "Could not make the starter executable - run: chmod +x '1 - Start Studio.command'"

say "------ result ------"
if [ -z "$PROBLEMS" ]; then
  echo "Setup finished clean. Double-click '1 - Start Studio.command'."
  echo "If macOS says 'unidentified developer': right-click the file -> Open -> Open."
else
  echo "Setup finished, but these are still wrong:"
  echo ""
  printf '%s' "$PROBLEMS" | sed '/^$/d' | awk '{print "  " NR ". " $0}'
  echo ""
  echo "If the studio does open, its Library page has a Health check button"
  echo "that re-runs these questions from inside the app."
  echo "What did get done stays done; re-running this script repeats nothing."
fi
