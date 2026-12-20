# JOJO Studio — Architecture

Faceless Shorts factory. One box, two doors (desktop Tk app, phone portal),
one pipeline, one crew. Every rule below was learned from a real incident.

## Money path

`main.run_automation_pipeline()` orchestrates six stage functions in this
same module — `stage_script → stage_voice → stage_clips → stage_render →
stage_sound → stage_merge`. Each stage takes explicit params, mutates the
shared `taken_*` lists only, returns its artifacts, aborts via RuntimeError
only. All lock handling, twin gates, ledgers and returns live in the
orchestrator; stages never touch the lock.

Engines (single owners, never reimplemented by callers): `content_gen`,
`script_ai`, `tts_engine`, `image_engine` (+`visual_matcher`), `video_engine`,
`sound_engine`, `upload_engine`, `thumbnail_engine`, `scout_engine`,
`qa_engine`, `niche_views`, `analytics_engine`, `reels_engine`.

## The two doors

- Desktop (`app.py` Studio): GENERATE → `_work` → `_run_all` → pipeline per
  topic. Honors the Auto-upload checkbox. Trial demos never upload.
- Phone/portal (`launcher.py --serve`): RUN / WORKDAY / drops / autopilot
  → `studio_agents.run_with_crew` → pipeline. Unattended paths upload.
- CLI: `main.py --topic/--batch/--series`, `company.py --workday/--daily`,
  `launcher.py --ship-one`, `studio_agents.py --execute`.

## One render at a time

`proc.try_claim_run()` claims `output/.run_lock.d/` by atomic mkdir; only
the owning PID may release; the holder heartbeats every stage (`touch_run`);
stale means dead-or-15-min-silent. Second caller gets `(False, holder)` and
refuses honestly. `proc.locked()` is the read path (idle loop, tests).

## Twin law

Only the YouTube channel blocks: `main.is_shipped_to_youtube()` checks the
uploads ledger (title twins + local-final meta-title twins). Local renders
are drafts. `director.decide()` additionally skips topics that failed in
the last 7 days. Batch dedup within a run is separate and stays strict.

## Vote law

Table debates end in `company.decide_qa_battle`: abstentions (uncertified,
absent, crashed) count for nobody, under 5 counted hands there is no
quorum, ≥65% of counted hands overrules QA, and the ruling names the
winner — never fake-unanimous. `debate()` returns the battle ruling.

## Ledgers (all through `safe_state`)

`safe_state` gives cross-process file locks (OS-released on death),
atomic temp+replace+fsync writes, `modify_json` read-modify-write and
`append_jsonl` bounded append. Hot writers (bus, lessons, journal, memory,
history, workday phases, KPI, exam cache, phone result) all use it.
Memory ledgers (`.used_titles` 500, `.used_lines` 2000, `.uploads` 500)
seed dedup; only the channel gates.

## Crew

11 agents in `studio_agents.py`, machine-bolted in `OWNERSHIP`, examined
through their own verdict/run_step, drilled dry (whispers, nothing filed).
Scout owns demand (choose/verify), QA holds the final filter, Fixer moves
only under GOD permit, Foreman wakes and answers. Idle life (`idle_life.py`)
keeps them conversing quota-free when cameras are down, silent on lock.

## Regression laws (run these)

`smoke_test.py`, `test_twin_law.py`, `test_vote_law.py`,
`test_speak_law.py`, `test_run_lock.py`. A law without a test file rots.

## Queued next

1. Agent `execute()` delegation onto `stage_*` (contracts exist; one proof
   render per rewired agent).
2. Asset retention (cap `assets/videos`, relativize cache keys).
3. Portal password rotation + secret-ignore audit.
