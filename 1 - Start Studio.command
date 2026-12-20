#!/bin/bash
# Double-click to run JOJO Studio. A Terminal window stays open showing the
# Log (same words as the app's Log pane) - minimize it, don't close it:
# closing Terminal stops the studio.
cd "$(dirname "$0")"
# Homebrew's folders, in the window's PATH whether or not the owner's shell
# profile ever learned about them. Without this the studio starts, looks
# beautiful, and then cannot find ffmpeg when it comes to render -- the one
# failure that reads as "the app is broken" instead of "the PATH is short".
for _p in /opt/homebrew/bin /usr/local/bin; do
  case ":$PATH:" in *":$_p:"*) ;; *) [ -d "$_p" ] && PATH="$_p:$PATH";; esac
done
export PATH
# Newest installed Python is not the one JOJO runs on: its packages refuse 3.14
# and refuse 3.10 and older, so pick the first interpreter inside the band and
# say so out loud if none is. Starting a refused interpreter is how a render
# dies three stages in, looking like a broken app.
for _c in /opt/homebrew/bin/python3.14 /opt/homebrew/bin/python3.13 \
          /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.11 \
          /usr/local/bin/python3.14 /usr/local/bin/python3.13 \
          /usr/local/bin/python3.12 /usr/local/bin/python3.11 \
          /opt/homebrew/bin/python3 /usr/local/bin/python3 python3; do
  if command -v "$_c" >/dev/null 2>&1 && \
     "$_c" -c 'import sys; v=sys.version_info[:2]; sys.exit(0 if v>=(3,11) and v<=(3,14) else 1)' 2>/dev/null; then
    exec "$_c" app.py
  fi
done
echo "JOJO Studio needs Python 3.11, 3.12, 3.13 or 3.14."
echo "This Mac has none of them on PATH, so the studio will not start."
echo "Run:  brew install python@3.14   (or 0 - Setup (run me first).sh)  then open it again."
exit 1
