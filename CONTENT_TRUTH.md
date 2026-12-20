# CONTENT TRUTH — one canonical dedup key for the whole house

Every gate, ledger, and scout path answers "same video?" with one
function: `content_gen.topic_core()` (+ `topic_twins()` for matching).

- Twin law: only the YouTube channel blocks (`main.is_shipped_to_youtube`
  via `topic_twins` vs uploads).
- Scout exclusion: shipped cores (`scout_engine` twin filter).
- Repeat bans: exact path OR dhash (pixels), plus basename pre-pass.
- Hook lab: winner + scores + choice log (`output/.hook_choice.jsonl`).
- Quota/retention cohorts: `output/.focus.json`, `output/.rematch.json`.

No second truth exists. Any new dedup MUST import topic_core —
a second implementation is a second law, and second laws ship dupes.
