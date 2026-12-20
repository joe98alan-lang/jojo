# PRIVACY INVENTORY — what the company holds, where, how long

Generated from code inspection (this file is the inventory).

| Data | Store | Retention | Exposed to |
|---|---|---|---|
| YouTube OAuth tokens | `token.json` (+ `token.<chan>.json`) local | until revoked | YouTube/Google APIs only |
| API keys (Pexels/Pixabay/Gemini/Groq/Dropbox/IG) | `.env` local (never synced/committed) | until rotated | respective provider APIs |
| Watch analytics (views/retention/subs) | `output/.forge/outcomes.jsonl` local | ledgers capped, never deleted | crew (KPI), student (training) |
| Scripts/titles/lines | `.used_*.json`, cuts files local | capped 500/2000 | dedup gates, student |
| Lessons/talk/bus | `.agent_lessons.json`, `.crew_talk.jsonl` local | capped 500/2000 lines | crew memory, student |
| Portal password | `.env` JOJO_WEB_PASS (rotatable) | until rotated | HTTP Basic gate |
| Renders/finals | `output/`, archive folder (`ARCHIVE_DIR`; default `D:/JOJO Finished Videos`, `~/` on mac) | 2-day local max, then the archive | YouTube on ship only |
| Receipts/errors | `.fail_receipts.jsonl`, `.errors.log` (capped) | 2000 rows | audits, drills |

Rules: local-first, no third-party trackers, no analytics exfil beyond
provider APIs required to operate, consent-first (OAuth browser grant
per channel; portal login before any view). Fixed links: privacy and
terms live at the money site (SITE_URL in content_gen).
