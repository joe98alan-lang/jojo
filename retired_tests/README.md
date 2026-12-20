# retired_tests

Suites whose SUBJECT was removed from the pipeline, kept on disk so the law
they proved is not silently forgotten. Nothing here is run by `run_tests.py`
(it globs `test_*.py` in the repo root only).

- `test_drafts_compete.py` — the draft lottery (`SCRIPT_CANDIDATES`,
  `pick_draft`, `_draft_concrete`). The drafting stage now writes ONE
  evidence-bound draft; a ranking between drafts that cannot be cited was a
  way to choose which lie to ship.
- `test_cold_read.py` — `cold_read` / `cold_reads` / `--cold-reads`. The
  label-free re-score existed to feed the numeric repair rounds. Its only
  reader is gone, so the ledger would have filled with rows nobody reads.
- `test_forced_lines_land.py` — the numeric `critic_pass(script, topic,
  niche)` lane. The force law itself is NOT retired: `critic_pass`'s evidence
  lane names unreceipted-figure lines to the critic by number, and
  `test_park_repair.py` now checks both halves (named, and landed changed).

Retired 2026-12-08, same pass that cut `critic_pass`'s numeric branch.
