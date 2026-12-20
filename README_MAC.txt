JOJO STUDIO - MAC ONE-SHOT GUIDE (macOS 26 Tahoe + 27 Golden Gate)
====================================================================
You get one clean run at this. Follow in order, skip nothing.

WHAT THIS FOLDER IS
A full copy of the studio tuned for macOS (Apple Silicon + Intel).
Your videos render as 1080x1920 mp4 — identical on Mac and PC.

STEP 1 - SETUP (once, ~15 min, needs internet)
  1. Open Terminal (Spotlight -> type Terminal).
  2. Type:  chmod +x
     (with a trailing space), then DRAG this file into Terminal
     and press Enter:
       0 - Setup (run me first).sh
     (Setup automatically unlocks "1 - Start Studio.command" too,
     so you only ever chmod this ONE file.)
  3. Drag "0 - Setup (run me first).sh" into Terminal again, press Enter,
     wait for DONE.

STEP 2 - KEYS (setup made .env for you; open it in TextEdit)
  Paste after the = sign, no quotes, no spaces:
    PEXELS_API_KEY    pexels.com/api (free) - footage (required)
    PIXABAY_API_KEY   pixabay.com/api (free) - extra footage (optional)
    GEMINI_API_KEY    aistudio.google.com -> Get API key (scripts)
    GROQ_API_KEY      console.groq.com -> API Keys (backup scripts)
    HF_TOKEN          huggingface.co/settings/tokens (clip matching)
    IG_USER_ID + IG_ACCESS_TOKEN   Meta developers (Reels, ~60 days)
    DROPBOX_APP_KEY + DROPBOX_APP_SECRET + DROPBOX_REFRESH_TOKEN
                      dropbox.com/developers (Reels middleman)
  Reels covers are automatic: each reel ships with its thumbnail,
  no black frames. If a cover ever fails, the reel still posts.

STEP 3 - YOUTUBE LOGIN (for Shorts uploads + retention stats)
  Put YOUR OWN client_secrets.json in this folder
  (Google Cloud -> project -> Credentials -> OAuth client ID -> Desktop).
  In the app: Channel tab -> Connect YouTube -> browser opens once.
  Retention needs one more: enable "YouTube Analytics API" in the
  same Cloud project, then Connect again.

STEP 4 - RUN
  Double-click "1 - Start Studio.command". First launch is slow
  (fonts/cache), then it opens like any Mac app. A Terminal window
  stays open showing the Log — minimize it, don't close it.

STEP 5 - OPTIONAL: THE NIGHT CREW
  Want JOJO to work while you sleep? In Terminal, from this folder:
      python3 launcher.py --install-autopilot
  macOS then books four jobs on its own scheduler (launchd):
      08:00 plan the day   09:00 ship one video
      22:00 read results   every hour, one quick stats pulse
  Each job writes its own log into output/ so a quiet night is still
  readable in the morning. One catch: a closed lid skips a job, so
  plug the Mac in. To hand the crew back to yourself:
      launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/com.jojostudio.ship.plist
  (swap "ship" for daily / outcomes / pulse to undo those too).

KNOW BEFORE YOU FLY
- Your private files (.env, token.json) stay on YOUR Mac. This package
  ships with NONE of them. Every new Mac adds its own (STEP 2-3).
- Drag-and-drop upload box: Windows-only feature. On Mac use BROWSE.
- Finished videos land in ~/JOJO Finished Videos (that's the Mac's own
  pictures-style folder). Set ARCHIVE_DIR in .env to point them anywhere.
- Render speed target <4 min/video like PC (Apple Silicon is faster).
- If anything prints an error, screenshot the Log pane — it names the fix.
