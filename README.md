# JOJO Studio — Faceless YouTube Shorts Factory

© 2026 JOJO Studio. All rights reserved. See LICENSE — the software
is proprietary: use it, publish its videos, but the burned-in
JOJO STUDIO stamp stays on every render and the code itself is not
for resale or copying.

Desktop app + pipeline that turns a topic into a fully edited, captioned
vertical video: AI script → voiceover → stock B-roll → captions → music →
thumbnail → YouTube upload + Instagram Reels. Anti-repeat ledgers guarantee
no two videos ever reuse lines, clips, or titles.

## 1. Requirements

- Python 3.11 to 3.14 (Windows 10/11 or macOS). `kokoro-onnx` and
  `onnxruntime` were imported on 3.14.7 on 2026-12-18; 3.9/3.10 are
  too old for the pinned packages.
- ffmpeg + ffprobe in PATH (`ffmpeg -version` must work)
- Internet (stock footage, AI, TTS are cloud APIs)

## 2. Install (5 minutes)

```bash
pip install -r requirements.txt
# CPU torch (small build — do NOT let pip pull CUDA):
pip install --index-url https://download.pytorch.org/whl/cpu torch
python setup_env.py      # creates .env from template, never overwrites
```

Paste your **free** keys into `.env` (see `.env.example` for where to get
each one). The app runs fully free: Pexels + Gemini + Groq + Edge-TTS cost
nothing. YouTube upload needs one browser login (OAuth); Instagram Reels
and Dropbox are optional.

## 3. Run

```bash
python app.py            # the Studio (recommended)
python main.py           # CLI single video: fill Topic, hit GENERATE
python smoke_test.py     # offline self-check — expect 6/6 OK
python test_content.py test_tts.py test_images.py test_video.py
```

Shorts land in `output/` (+ your archive folder, configurable in `main.py`).

## 4. Make it yours (2 strings)

- Channel name on every upload: `BRAND_CHANNEL` / `BRAND_STUDIO`
  at the top of `content_gen.py`.
- Video watermark: `watermark=` default in `video_engine.create_video`.
- Voices: Kokoro Heart (default) + Kokoro Michael, local + free. The
  ~115MB model auto-downloads once; pick either in the app dropdown.

## 5. Before you hand this to anyone (seller checklist)

Delete / exclude — these are YOUR private data, not the product:

- `.env`, `token.json`, `client_secrets*.json` (keys + Google login)
- `assets/voice_ref/*.wav` (your voiceprint)
- `output/` videos + `assets/audio/` + `assets/videos/` (gigabytes of
  your footage; folders stay, `.gitkeep` keeps them valid)
- the finished-videos archive (default `D:/JOJO Finished Videos`, or
  `~/JOJO Finished Videos` on a Mac; or hand it over deliberately)
- `output/.sync_log.json`, `*.corrupt` backups, ledger files if you want
  the buyer to start with zero anti-repeat history

`sync_portable.py` already quarantines secrets off the portable mirrors
on every sync. `.gitignore` covers all of the above for git.

## 6. Project map

| File | Job |
|---|---|
| `app.py` | Studio UI (CustomTkinter), batch queue, uploads |
| `main.py` | Pipeline: script → voice → clips → edit → captions → thumb |
| `content_gen.py` | Templates, twin/coverage/specificity gates, metadata |
| `script_ai.py` | Gemini + Groq expert drafts, tolerant JSON parser |
| `tts_engine.py` | Kokoro local voices, Edge/gTTS silent fallback |
| `image_engine.py` | Pexels/Pixabay ladder, CLIP visual match, repeat bans |
| `video_engine.py` | Assembly, grading, ASS captions, semantic audit |
| `upload_engine.py` | YouTube OAuth upload · `reels_engine.py` IG Reels |
| `scout_engine.py` | Demand-proven topic scouting · `niche_views.py` views data |
| `qa_engine.py` / `health.py` | Preflight checks, project doctor |
| `safe_state.py` | Atomic JSON ledgers, corrupt-file recovery |
| `sound_engine.py` / `thumbnail_engine.py` | Procedural SFX/music, thumbnail checker |

## 7. Verified status

`py_compile` clean · `pyflakes` clean · `smoke_test.py` 6/6 ·
`test_content / test_tts / test_images / test_video` pass ·
 twin/coverage/specificity gates unit-verified · mirrors byte-identical
via `sync_portable.py`.
