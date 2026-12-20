"""First-run setup: creates .env from the documented template.

SAFE: never overwrites an existing .env (your live keys survive).
Writes .env.example always (ships with the project for buyers).
Run:  python setup_env.py
"""
from pathlib import Path

BASE = Path(__file__).resolve().parent

TEMPLATE = """# JOJO Studio — paste your own free keys, never share this file.
# Pexels (free): https://www.pexels.com/api/  (B-roll footage)
PEXELS_API_KEY=paste_your_free_key_from_pexels_com_here
# Pixabay (free, optional second pool): https://pixabay.com/api/docs/
PIXABAY_API_KEY=
# Gemini (free): https://aistudio.google.com/  (expert scriptwriter)
GEMINI_API_KEY=
# Groq (free, second AI brain): https://console.groq.com/
GROQ_API_KEY=
# HuggingFace (free, visual matching + AI fallback): https://huggingface.co/settings/tokens
HF_TOKEN=
# Instagram Reels (optional): Meta developer app user ID + token
IG_USER_ID=
IG_ACCESS_TOKEN=
# Dropbox (optional, Reels middleman): app key/secret + refresh token
DROPBOX_APP_KEY=
DROPBOX_APP_SECRET=
DROPBOX_REFRESH_TOKEN=
# Defaults
NICHE=Personal Finance
TOPIC=How to make money online 2026
"""

example = BASE / ".env.example"
if __name__ == "__main__":
    # Import-safe (sweep: these lines wrote files on any import).
    # `python setup_env.py` still runs them; importing does nothing.
    example.write_text(TEMPLATE, encoding="utf-8")
    print(f"Wrote {example.name} (safe to ship).")

    target = BASE / ".env"
    if target.exists():
        print(".env already exists — left untouched (your keys are safe).")
    else:
        target.write_text(TEMPLATE, encoding="utf-8")
        print("Created .env from template — paste your keys into it.")
