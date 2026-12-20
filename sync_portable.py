"""One-way mirror: yt_automation -> Desktop portables. Master never pulls.
Run: python sync_portable.py  (logs hashes to output/.sync_log.json)
"""
import argparse
import hashlib, json, os, re, shutil, sys
from pathlib import Path
from datetime import datetime

from ship_guard import (PORTABLE_VERSION, VERSION_STAMP_FILE, ShipGuardError,
                        add_owner_override_argument, assert_receipt_current,
                        require_green_suite, stamp_portable,
                        _atomic_replace_bytes)

BASE = Path(__file__).resolve().parent
VERSION = PORTABLE_VERSION
DESKTOP = Path.home() / "OneDrive" / "Desktop"
PORTABLES = [DESKTOP / "YT-Automation-Studio", DESKTOP / "YT-Automation-Studio-mac",
             # Protocol: every shippable copy stays identical — flash disk
             # (E:) sale + mac + home sale folder. The launchers are in
             # SYNC_FILES below and DO mirror; this line used to claim they
             # were "never touched", and that claim cost a night of reading:
             # measured 2026-12-18, every copy on this PC still carried the
             # old "3.11 to 3.13" gate while master allowed 3.14 — and this
             # machine has only 3.14, so the copy's own front door answered
             # the double-click with a "go install older Python" box.
             Path("E:/JOJO-Studio-SALE"), Path("E:/JOJO-Studio-MAC"),
             Path.home() / "JOJO-Studio-SALE"]
# His own installed app -- the one the Desktop shortcut actually launches.
# It was never in PORTABLES, so for five days every fix landed in the sale
# folders and in front of a buyer, but not in front of him. Measured
# 2026-11-07 on AppData/Local/Programs/JOJO Tesla: app_qt.py from 2026-11-02
# against master 2026-11-05, 43 files differing and 50 missing outright,
# research_engine.py among them -- so the truth teeth he was told were
# installed could not even import. His complaint the same night was
# "after everything, jojo still stutters", and the answer was this list.
# It carries his live keys, so it is mirrored file-for-file and NEVER
# stripped: see the OWN_COPIES guard in main().
OWN_COPIES = [Path.home() / "AppData" / "Local" / "Programs" / "JOJO Tesla"]
SYNC_FILES = ["main.py", "app.py", "image_engine.py", "video_engine.py",
              "content_gen.py", "tts_engine.py", "sound_engine.py",
              # B40: the voice preview plays in process. Without this file
              # the Preview button raises ImportError and the user hears
              # nothing at all.
              "voice_player.py",
              "script_ai.py", "scout_engine.py", "qa_engine.py",
              # The offline judge. It ships because script_ai reads it as the
              # last critic lane; on a machine with no GGUF on disk every entry
              # point answers "no GGUF on disk" and starts nothing, so a buyer
              # who never downloads a weights file pays no RAM and no download.
              "twil_engine.py",
              "visual_matcher.py", "upload_engine.py", "reels_engine.py",
              "thumbnail_engine.py", "health.py", "requirements.txt",
              "safe_state.py", "sync_portable.py",
              # Runtime imports (protocol 2026-09-26: portables crashed
              # without them — app/scout/health import these lazily).
              "analytics_engine.py", "proc.py", "channel_art.py",
              # The board's Numbers card reads this through controller_qt, and a
              # portable without it shows an empty card instead of the numbers.
              "numbers_engine.py",
              "connection_checks.py",
              "glasshero.py", "icon_maker.py",
              # JOJO local voice pilot (dormant without its stack).
              "jojo_voice.py",
              # Studio crew: 7 employee agents (thin orchestration).
              "studio_agents.py",
              # Director: daily channel study + directive writer.
              "director.py",
              # Company: rooms, KPI, clubhouse, curriculum.
              "company.py",
              # Launcher: OneDrive drop + local one-tap page.
              "launcher.py",
              # Quick edit without re-render (buyer trust feature).
              "quick_edit.py",
              # Trial proof (3-video free run + commercial terms).
              "TRIAL_README.txt",
              # Dev + buyer trust: tests and setup must never go stale
              # (proven: portables carried the key-wiping setup_env for weeks).
              "setup_env.py", "smoke_test.py", "test_content.py",
              # The honest-voice law travels with the code it polices: a
              # buyer's copy can re-prove offline that the channel never
              # claims a life it did not live and that the teaching floor
              # wants specifics, not stuffed digits.
              "test_honest_voice.py",
              # First-run wizard: without it a buyer's install is a folder
              # of blank keys and no way to become his own channel.
              "first_run.py",
              "test_images.py", "test_tts.py", "test_video.py",
              ".env.example",
               # Imported at runtime by the files above (proven: portables
               # crashed with ModuleNotFoundError without them).
               "ai_visuals.py", "niche_views.py", "series.py",
               # Failure receipts + quality gate + training loop + door
               # drills: imported/read at runtime or run by buyers; stale
               # copies audit against old laws (proven: twin/validation
               # drift between master and copies).
               "failreceipt.py", "quality_gate.py", "train_loop.py",
               # quality_gate's loop_chain telemetry imports loops, and loops
               # reuses filmable's Arabic fold. A copy without them does not
               # skip the reading -- it writes "NOT MEASURED" into every
               # .gate.json while looking healthy, which is the dark
               # instrument B54 exists to forbid. All three travel together.
               "loops.py", "filmable.py",
               # The writing layer now reads pages before it drafts, and
               # quality_gate reads that brief back as receipts. A copy
               # without the engine is a copy that invents numbers and
               # parks on them -- both halves travel together.
               "research_engine.py",
               # The machine reviewer is the road research_engine signs into: a
               # copy without it does not fail loudly, main.py imports it inside
               # a try, so the draft silently stops being measured and every
               # downstream stage loses the demonstration teeth. It travels with
               # research_engine on purpose.
               "storyboard_review.py",
               "channels.py", "poll_orders.py", "eval_gate.py",
               "forge_dataset.py",
               # Proven 2026-11-01 by the Tesla build's import check: these
               # five are imported by main.py / launcher.py / company.py from
               # inside try blocks, so a copy missing one does not crash --
               # it skips the work quietly. gates.py is the hard ship gate:
               # a copy without it reports green without ever measuring.
               "gates.py", "error_budget.py", "scout_diet.py",
               # The Away Link (B34, 2026-11-06): the only door a buyer with
               # one laptop and no accounts can reach from a phone. launcher
               # imports it lazily, so a copy without the file still serves
               # its pages -- the link button simply says it is unavailable.
               "portal_link.py",
               "idle_life.py", "sync_protocol.py",
               # The visual system. app.py and first_run.py both do
               # `from theme import *`, so a copy that gets the new UI
               # without these two files does not fall back to the old
               # look -- it dies on ModuleNotFoundError at startup.
               "theme.py", "icons.py",
               # The Qt shell. app.py hands over to app_qt whenever PySide6
               # is importable, so a copy that receives the new app.py without
               # these four files silently runs the old Tk build -- which is
               # the build that duplicates page frames and flickers. The entry
               # point and its UI modules must always travel together.
               "app_qt.py", "controller_qt.py", "qt_icons.py", "wizard_qt.py",
               "clip_page.py", "clip_engine.py", "clip_ranker.py", "clip_pipeline.py",
               "clip_signals.py", "clip_publication.py",
               # The watch lane: without it the machine ships a video about a
               # source it never opened, which is the complaint that started it.
               "source_watch.py",
               # The standalone-viewer laws (2026-12-17): a cut that opens on
               # "and then", or ends mid-sentence, is not a Short no matter how
               # interesting the moment was. One export in the lane's history
               # and no headless caller at all is what that gap cost.
               "clip_laws.py",
               "test_clip_engine.py", "test_clip_page.py", "test_clip_link.py", "test_clip_ranker.py",
               "test_clip_pipeline.py", "test_clip_signals.py", "test_clip_vlm.py", "test_publication_safety.py",
               # Audit batteries: a copy whose tests predate its code
               # reports green lies. Tests travel with the code they test.
               "drill.py", "spotcheck.py", "test_door.py",
               "test_twin_law.py", "test_speak_law.py",
               "test_portal_proof.py", "test_vote_law.py",
               # The ledger's fault/note law and the read-or-say-so vote are
               # both shipped behaviour; a copy without this test can file
               # 2,000 rows of weather as failures and never be accused of it.
               "test_fault_or_note.py",
               # The palette audit reads the live widget tree; a copy without
               # it can ship stock-blue widgets that no grep can find.
               "test_palette.py",
               # Page frames are created six-up and packed one at a time. A
               # copy that regresses this paints five pages underneath the one
               # you asked for, and it only shows on resize or scroll -- which
               # is no test at all unless the test ships with the fix.
               "test_pages.py",
               # The interface laws of 2026-12-16: the app constructed on a
               # missing theme token and would not have opened, a leaked layout
               # row painted a blank band over the pick title, and the Growth
               # board counted 37 orders into 0 per lane. All of it is only
               # catchable by rendering the real window, so the laws travel
               # with their camera -- output/_ui_shot.py is declared with the
               # other output/ tools below.
               "test_front_door.py",
               "test_siege.py", "test_panel.py", "test_adversarial.py",
               "test_super_mega.py", "run_tests.py", "ship_guard.py",
              # Task #180: the guard itself travels, so a portable or Tesla
              # payload re-runs the same canonical suite before its own writes.
              "test_distribution_guard.py",
               # run_tests.py globs test_*.py in the folder it lives in. Any
               # test left out of this list stays at whatever vintage the
               # copy was made, and a stale test names an API the copy no
               # longer has -- the red is the test's, not the app's. Proven
               # twice this way: test_ui_final/test_all_buttons still called
               # app.pages and _settings_show after the settings rewrite.
               "test_ui_final.py", "test_all_buttons.py", "test_buttons.py",
               "test_compile2.py", "test_dict.py", "test_idle_gate.py",
               "test_order_intent.py", "test_pwa.py", "test_run_lock.py",
               "test_brain_quota.py", "test_budget_law.py",
               "test_simple.py", "test_stay_green.py",
               # The three laws added 2026-11-03 travel with their code:
               # Arabic captions must read right-to-left on the buyer's own
               # ffmpeg (test_rtl_captions), a spoken line is synthesised
               # once ever (test_voice_cache), and the script critic has a
               # third brain that cannot rate-limit (test_local_critic_lane).
               "test_rtl_captions.py", "test_voice_cache.py",
               "test_local_critic_lane.py",
               # OMEGA 4.1 (2026-11-05). Every one of these is a law with code
               # behind it, and run_tests.py globs test_*.py where it lives: a
               # copy that gets the new engines but not their tests runs a stale
               # battery and reports green without ever measuring the cliff, the
               # held lane or the spoken money word.
               "test_cliff.py", "test_lane_hold.py", "test_money_voice.py",
               "test_hooks.py", "test_wallet.py", "test_park_resume.py",
               # A NameError inside a try is a rule that looks enforced and
               # never runs, which is how every gate receipt this machine wrote
               # carried no digest (2026-12-16). Compiling cannot see it.
               "test_dead_names.py",
               "test_recovery_spine.py", "test_nightly_brain.py",
               "test_ship_metadata.py", "test_gates.py",
               "test_error_budget.py", "test_keyless_card.py",
               "test_thumb_plate.py",
               # A line whose subject the archive has never filmed used to fall
               # straight to a painted card, and the buyer's copy could not tell
               # a slideshow from a choice (2026-12-16).
               "test_buy_rung.py",
               # B35 (2026-11-06): the coverage law parked a click that named
               # its subject, and the shipped corpus proves the law was the
               # broken half. B34: the Away Link's three product laws. A copy
               # that loses these tests regresses both quietly.
               "test_topic_coverage.py", "test_portal_link.py",
               # B36 (2026-11-06): 12 of the 552 lines spoken by that day's
               # videos were the local brain's own deliberation, and the
               # coverage alarm read one of those videos as a perfect 8/8.
               # A copy without this test can quietly go back to reading its
               # notes to the viewer.
               "test_reasoning_leak.py",
               # B39 (2026-11-07): a real 1965 from a Frito-Lay sentence
               # receipted a fake "eBay's 1965 fee guide", because receipts
               # were compared as a bag of digits with the sentence thrown
               # away. A copy without this test can still ship a citation no
               # page made.
               "test_attribution.py",
               # B39 part two (2026-11-07): the teeth were built and shipped,
               # and he still saw the old app, because this tool never listed
               # AppData/Local/Programs/JOJO Tesla. This test fails the suite
               # if his own installed copy drifts from the code being synced.
               "test_installed_copy.py",
               # Settings save/probe regressions must run in every copy too.
               "test_connection_checks.py", "test_qt_voice_fallback.py",
               "test_qt_theme.py",
               # B40 (2026-11-07): the Preview button called a two-argument
               # coroutine with one argument, so it threw TypeError into the
               # log panel while the screen promised sound. A copy without
               # this test can ship a button that has never worked.
               "test_voice_preview_lane.py",
               "test_facts_to_script.py", "test_shot_queries.py",
               "test_translation_validator.py",
               "test_lesson_ledger_sandbox.py",
               # The buyer-copy law (2026-11-05): the privacy page, the buyer
               # licence and the installer's promises are documents a buyer
               # reads. A copy that ships the files but loses this test can
               # regress the wording back into a wall with nobody noticing.
               "test_buyer_copy.py",
               # The brain that writes the script must read this channel's
               # own ledger, live -- a hand-typed stat that cannot move is
               # how the drafts kept repeating the hook mistake.
               "test_live_channel_note.py",
               # Measured 2026-11-06 while syncing the draft-ladder fix: five
               # of the newest laws were NOT in this list at all, so every
               # portable ran a stale battery and reported green without
               # ever measuring the draft lottery (test_drafts_compete), the
               # forced lines (test_forced_lines_land), the title lane
               # (test_title_reframe), the voiceover cold start
               # (test_voice_coldstart) or the brain ladder itself
               # (test_brains_answer). A law that does not ship is a law a
               # copy is free to break.
               # test_drafts_compete and test_forced_lines_land were retired
               # to retired_tests/; a declaration that points at a file the
               # master no longer has makes every copy "missing" it forever.
               "test_title_reframe.py", "test_voice_coldstart.py",
               "test_voice_tier.py",
               # A voice that claims Spanish/Arabic/Hindi must never be
               # handed English. Three separate doors (validator, translation
               # cache, both mouths) plus the gate shake on one instrument
               # (script_ai.lang_of), and the owner heard the lie globally.
               "test_voice_language_truth.py",
               "test_brains_answer.py",
               # Three modules each owned a Windows "D:/..." archive default.
               # On macOS that string is a RELATIVE path, so every Mac render
               # archived into a folder named "D:" inside the app. One
               # resolver now, and this test keeps the other two from
               # re-growing their own.
               "test_mac_archive_location.py",
               # A Mac's two locks: msvcrt and windll do not exist there, and
               # both handlers answered "assume it worked" -- so the ledger
               # wrote unexclusive and a crashed render locked the studio out.
               "test_mac_readiness.py",
               # Two honesty laws written 2026-11-03, both born from the same
               # Arabic GoDaddy run: a figure under 100 stopped being free the
               # moment a company guarantees it ("SLA guaranteed 24-hour
               # response" against a page that only promises 24/7), and a
               # brief that never read the vendor's own pages stopped being a
               # final answer. The buyer's copy ships both code and proof.
               "test_claim_figures.py", "test_research_cache.py",
               "test_script_grammar.py", "test_pool_honesty.py",
               "test_ui_honesty.py", "test_stub_door.py",
               "test_arabic_narrator.py",
               # The four laws the first real Arabic video earned on
               # 2026-11-04, each measured on the shipped copy and not just
               # the factory: a translated edition is judged tongue-in-Arabic
               # / intent-in-English, a run that never uploaded leaves a
               # non-zero exit behind, one model's empty day pool banks only
               # that model, and a feed trim cannot end a title on a bare
               # number. All four run offline against faked vendors.
               "test_gate_tongue_merge.py", "test_arabic_rescue_tier.py",
               "test_title_lane.py", "test_tashkeel_window.py",
               # 2026-12-17: a draft that arrives with stray punctuation is
               # read, not thrown away, and a lane that answered is never
               # filed as a closed door. Both halves are pinned here.
               "test_draft_salvage.py",
               # 2026-12-17: the clip laws travel with their plants, or a buyer
               # copy ships the lane that exports a clip starting on "and then".
               "test_clip_laws.py",
               # B49-B52 (2026-11-09), the repair-law sequence: a park reads
               # its OWN draft instead of drawing a new one
               # (test_park_repair), a line with no honest figure says what
               # CHANGES instead of going flat (test_number_or_change), a
               # shipped video that says "comment STEP" records the debt it
               # owes viewers (test_promise_ledger), and a critic that is not
               # told the topic measures the lines a judge only understood
               # because of the label (test_cold_read). Four laws; a copy
               # without them regresses all four quietly.
               # test_cold_read retired to retired_tests/ (see above).
               "test_park_repair.py", "test_number_or_change.py",
               "test_promise_ledger.py",
               "outbox.py", "test_guard_law.py", "test_title_shape.py",
               "test_footage_match.py", "test_query_shape.py",
               "test_batch_outcomes.py", "test_state_records.py",
               # The clip lane's own publisher: clip_page.py and
               # clip_pipeline.py both import it at runtime, so a buyer's copy
               # without it dies on the first clip job -- not a missing test, a
               # missing feature. clip_index.py is the pool index filmable and
               # image_engine read. Both were simply never declared.
               "clip_publisher.py", "clip_index.py",
               "test_clip_publisher.py", "test_storyboard_pipeline.py",
               "test_render_ship_accounting.py", "test_distribution_manifest.py",
               # The ship door (2026-12-17): six orders queued in October,
               # November and December drained in one sweep and four went PUBLIC
               # without one re-read. A copy without this file has no proof the
               # door still holds.
               "test_ship_door_fit.py",
               "test_test_isolation.py", "test_loops.py",
               # The one scoreboard (2026-12-15). Views on YouTube and
               # Instagram are the objective the crew is graded on, so the
               # ledger is a module, not a habit: a bet is written to disk
               # before the outcome exists, and `claim()` refuses to call a
               # thin feed a result. studio_agents imports it inside the
               # foreman's shift, so a copy without objective.py does not
               # crash -- it produces videos whose bets are never filed, which
               # is exactly the unaccountable crew this replaced. Its test
               # proves the refusals, not just the arithmetic.
               "objective.py", "test_views_objective.py",
               # "The fixes buttons dont fix a damn thing" (2026-12-18). A verb
               # on a card must have an operation behind it and a receipt in
               # front of it; without this test a copy can go straight back to
               # buttons that change pages and a primary slot that only opens a
               # developer website.
               "test_button_verbs.py",
               # Copyright rides with every copy. No LICENSE = no shield.
               "LICENSE", "LICENSE-BUYER.txt", "THIRD-PARTY-NOTICES",
               "assets/fonts/Anton-Regular.ttf",
               # The OFL obliges every copy that ships the font to carry the
               # licence text with it; a buyer's folder without it is a breach
               # of the only font licence in the product.
               "assets/fonts/OFL-Anton.txt",
               # Regenerates THIRD-PARTY-NOTICES from the packages themselves.
               # Ships so a macOS build re-derives its own list (pyobjus is a
               # macOS-only package this machine cannot speak for).
               "tools/notices.py",
               # The desktop face itself. app.py loads this at boot and, when
               # it is absent, customtkinter quietly serves its stock blue
               # theme: 439 off-palette colours on a buyer's screen and no
               # error anywhere. Proven by the installer's launch audit.
               "assets/nova-theme.json",
               # The phone console installs as an app on the home screen; the
               # manifest names these three icons and a missing one is a
               # generic square where the JOJO mark should be.
               "assets/pwa/icon-192.png", "assets/pwa/icon-512.png",
               "assets/pwa/apple-touch-icon.png",
               # test_portal_proof.py reads them to prove the portal and the
               # desktop agree on the same palette. Without them the shipped
               # test battery fails on a buyer's machine.
               "assets/skin/palette.json", "assets/skin/tokens.json",
               # thumbnail_engine.py looks for this cascade next to the app
               # first and only then falls back to cv2.data.haarcascades --
               # and inside a frozen build that fallback depends on the
               # PyInstaller hook having carried OpenCV's data folder. Ship
               # the file the code asks for, not the one it hopes for.
               "assets/cv/haarcascade_frontalface_default.xml",
               # drill.py points at this map by name; a copy that promises a
               # document it does not carry is the lie this build keeps
               # removing.
               "README_MAP.md",
               # README.md is the same promise in the other direction: the
               # guard requires it in every payload and test_buyer_copy reads
               # it as buyer paperwork (no stale Python floor). Declaring the
               # other two READMEs and not this one is what made the installer
               # abort with PAYLOAD INCOMPLETE on 2026-12-15 while every test
               # stayed green -- the missing file was the manifest's, not the
               # document's.
               "README.md",
               # The taste law. content_gen._taste_cfg() reads this and, on
               # any failure, falls back to a builtin list that is only
               # ["guaranteed"] -- so a copy without it lets "NO WORK, all
               # play" and "do nothing, get rich" through the title gate the
               # master blocks. Proven: test_adversarial passes on master and
               # fails inside a clean Tesla install.
               "config/taste.json", "config/scout.json",
               # Launchers + the Mac guide. They used to live only inside the
               # copies, which meant the master could not build a Mac
               # installer and a fix to one launcher never reached the others.
               # Master is now the source of truth for all five.
               "0 - Setup (run me first).sh", "1 - Start Studio.command",
               "0 - START JOJO Studio.bat", "1 - First Time Setup.bat",
               "README_MAC.txt",
               # Buyer paperwork that travels with the code: the picture
               # SOP for getting every key (printable, works offline), and the
               # disclosure page LICENSE-BUYER.txt points at.
               "docs/KEYS_SOP.html", "docs/PRIVACY.html",
               # The two install SOPs a buyer reads before anything else. They
               # live here, in the repo, because the Desktop copies rot the
               # moment an installer message changes -- and they changed: the
               # Python band and the disk figure are what stopped installs.
               "docs/INSTALL-WINDOWS.txt", "docs/INSTALL-MACOS.txt",
               # The widening law (2026-12-16). The channel is wide, and three
               # picking-layer gates used to hard-code four money lanes while
               # the writer already supported eight niches -- so a lane the
               # picker could not name did not exist, and a copy that loses
               # this suite can quietly go back to that. run_tests.py globs
               # test_*.py, so it runs wherever it lands.
               "test_wide_lanes.py",
               # Beat grounding (2026-12-16). An octopus short recited the
               # animals lane's pigeon anecdote and a Khabib short opened on a
               # biography nobody had read; a copy without this suite can ship
               # invented particulars again.
               "test_beat_grounding.py",
               # The fiction door (2026-12-16). The machine published a
               # creepypasta as an event, with errands for the viewer and its
               # own script pasted into the description. Three vetoes plus the
               # description law live here; without them the wide lanes have no
               # defence against a page that invents on purpose.
               "test_fiction_door.py",
               # The title maker (2026-12-16). The ship path used to publish
               # the scraped topic string as the video title, so a copy that
               # loses this suite can go back to wearing other channels'
               # clicks without any test noticing.
               "test_title_maker.py",
               # The source pairing law (2026-12-17). The shift printed "source
               # watched" for a pick whose watched film was a silent notebook
               # factory, because the demand row threw away the video id it was
               # cut from and an exact-title miss fell back to the shelf's
               # biggest numbers. A copy without this suite can lie about what
               # it watched again.
               "test_source_watch.py",
               # Vendor copy (2026-12-17). Three DANA printer catalogue
               # sentences passed coverage 8/8, the entity alarm and the
               # evidence seal and reached the draft. A copy that loses this
               # suite can air an advertisement as a story.
               "test_ad_copy.py",
               # The review-repair lane (2026-12-16). A refusal that names the
               # line, the index and the token is a work order, not the end of
               # the night: three attempts in one shift parked on one
               # unsourced "1 minute". A copy that loses this suite can go
               # back to burning a whole shift on a single figure.
               "test_review_repair.py",
               # The shelf that proves a guard is named by a death, the clock
               # quarantine, and the public-video receipt. These read the live
               # machine, so they belong with it: a copy without them reports
               # green without ever killing anything. The shelf refuses to run
               # while a render holds output/.run_lock.d.
               "output/_mut_shelf.py", "output/_served_quarantine.py",
               "output/_public_proof.py",
               # The interface camera (2026-12-16). The owner's law on UI work
               # is that his eyes are the verdict, not my measurements, and a
               # suite that never renders a page cannot see a page. This is how
               # a copy of the machine looks at itself without putting a window
               # on a screen.
               "output/_ui_shot.py"]
# Those four tools live under output/, which a buyer's payload must never
# receive: that folder is the owner's unfinished work -- renders, run locks,
# the shelf of topics his channel is about to publish. So they travel to his
# copies (a copy that cannot kill its own guards reports green for nothing) and
# stop at the payload door. build_tesla.collect() aborts on a blocked name it
# was not told about, so adding a fifth file under output/ to SYNC_FILES stops
# the build until it is listed here on purpose.
BUYER_EXCLUDE = ["output/_mut_shelf.py", "output/_served_quarantine.py",
                 "output/_public_proof.py", "output/_ui_shot.py"]
# Tesla: the Windows installer source travels too, so any copy can rebuild
# the buyer .exe from its own (already synced) files. The built exe does NOT
# sync -- a stale installer is worse than none, and build_tesla.py screens
# every payload for secrets before it lets a build through.
TESLA_FILES = ["tesla/TeslaSetup.cs", "tesla/build_tesla.py",
               "tesla/build_tesla_mac.py", "tesla/build_tesla_mac_personal.py",
               "tesla/stage_mac_zip.py"]
# Existing installer hand-off folders keep their paperwork current without
# rebuilding an installer the owner has not authorized.
PACKAGED_DOCS = [
    (DESKTOP / "JOJO Studio - Windows" / "1 - Install JOJO Studio (Windows).txt",
     "docs/INSTALL-WINDOWS.txt"),
    (DESKTOP / "JOJO Studio - Windows" / "JOJO SETUP"
     / "1 - Install JOJO Studio (Windows).txt", "docs/INSTALL-WINDOWS.txt"),
    (DESKTOP / "JOJO Studio - macOS"
     / "1 - Build and install JOJO Studio (macOS).txt", "docs/INSTALL-MACOS.txt"),
]
# Brand icons: tray + taskbar + shortcut art. Tiny, guarded at runtime,
# but a copy without them looks broken to a regular user.
ICON_FILES = ["assets/app.ico", "assets/icon_neon.png", "assets/icon_red.png"]
# Secrets must NEVER travel: a shared flash-disk with token.json IS the
# channel. Quarantined on every sync (proven leak: -mac carried all three).
NEVER_SYNC = [".env", "token.json", "client_secrets.json",
              "client_secrets.desktop-backup.json", "client_secrets.json.backup"]

def stamp_sop_size(base=None, doc="docs/INSTALL-WINDOWS.txt", write=True,
                   entries=None):
    """Rewrite the buyer-facing size sentence from the list it describes.

    The Windows SOP promises "the app's own 220 files - 7.5 MB of Python". The
    file count gets re-typed whenever a file joins the payload; the megabytes
    used not to, so the payload grew to 7.57 MB and the document kept claiming
    7.5. test_buyer_copy measures the payload and refuses the lie, which is
    correct -- but a number that can only be kept true by remembering is not
    true, it is a habit. This computes the pair from SYNC_FILES + ICON_FILES,
    the exact list the installer packs, and writes it back.

    Returns (n, mb, changed); raises nothing the caller can act on better than
    the file write already says.
    """
    # A caller that names its own list owns the whole list: no icons added.
    entries = (list(SYNC_FILES) + list(ICON_FILES)) if entries is None \
        else list(entries)
    # BASE is read here, not in the signature. A default argument is frozen at
    # import time, so a test that moves BASE into a temp folder still wrote the
    # live repo's paperwork -- measured 2026-12-16, when the guard sandbox
    # rewrote this file's size sentence to "1 files - 0.0 MB of Python".
    base = Path(base) if base is not None else BASE
    n = len(entries)
    mb = sum(os.path.getsize(str(base / f)) for f in entries
             if (base / f).is_file()) / 1048576.0
    p = base / doc
    try:
        text = p.read_text(encoding="utf-8")
    except OSError:
        return n, mb, False
    new = re.sub(r"\d+ files - \d+(?:\.\d+)? MB of Python",
                 f"{n} files - {mb:.1f} MB of Python", text, count=1)
    if new != text and write:
        _atomic_replace_bytes(p, new.encode("utf-8"))
    return n, mb, new != text


def _tally(log):
    """(synced, stamped, rewritten) from the rows a sync wrote.

    A row that is not a record raises instead of crashing the count: on
    2026-12-16 a plain sentence was appended to the log, every file was copied,
    and the run died with "string indices must be integers" on its way to the
    summary -- a finished sync that reported nothing.
    """
    bad = [e for e in log if not isinstance(e, dict) or "status" not in e]
    if bad:
        raise ShipGuardError(
            f"sync log holds {len(bad)} row(s) that are not records with a "
            f"status, first: {str(bad[0])[:60]!r}")
    counts = {"synced": 0, "stamped": 0, "rewritten": 0}
    for e in log:
        if e["status"] in counts:
            counts[e["status"]] += 1
    return counts["synced"], counts["stamped"], counts["rewritten"]


def md5(p: Path) -> str:
    return hashlib.md5(p.read_bytes()).hexdigest()[:12]


def _sync_bytes(target: Path, data: bytes) -> None:
    if target.is_file() and target.read_bytes() == data:
        return
    _atomic_replace_bytes(target, data)
    if target.read_bytes() != data:
        raise ShipGuardError(f"copied bytes do not match: {target}")


def _main(argv=None):
    ap = argparse.ArgumentParser()
    add_owner_override_argument(ap)
    a = ap.parse_args(argv)
    # This must remain the first operation in main: quarantine, mkdir, copy,
    # prune, stamp, and the sync log are all downstream of one suite verdict.
    log = []
    # The buyer-facing size sentence is regenerated here, from the exact list the
    # installer packs -- arithmetic over a manifest, not a claim of quality, so it
    # blesses nothing. It cannot sit after the verdict: the document lives inside
    # the tree the receipt fingerprints, so rewriting it post-verdict revoked this
    # run's own authorization (measured 2026-12-16: the guarded sync refused
    # itself). Every write to a destination stays downstream of the verdict.
    _sn, _smb, _schanged = stamp_sop_size()
    if _schanged:
        # Same shape as every other entry: the log is saved as JSON and read
        # back by the guard suite, which counts statuses. A sentence dropped in
        # here instead of a row crashed that count on 2026-12-16.
        log.append({"file": "docs/INSTALL-WINDOWS.txt", "dst": str(BASE),
                    "status": "rewritten",
                    "detail": f"{_sn} files, {_smb:.1f} MB"})
        print(f"STAMPED docs/INSTALL-WINDOWS.txt: {_sn} files, "
              f"{_smb:.1f} MB of Python")
    # This must remain the first operation that touches a destination:
    # quarantine, mkdir, copy, prune, stamp, and the sync log are all downstream
    # of one suite verdict.
    try:
        receipt = require_green_suite(
            "sync_portable.py", base=BASE, pre_deploy=True,
            owner_override=a.owner_red_override, version=VERSION)
    except ShipGuardError as exc:
        print("SYNC REFUSED: " + str(exc), file=sys.stderr)
        return 1

    assert_receipt_current(receipt)
    payload = []
    for name in SYNC_FILES + TESLA_FILES + ICON_FILES:
        src = BASE / name
        if src.is_file():
            payload.append((name, src.read_bytes()))
    vref = BASE / "assets" / "voice_ref"
    voice_names = set()
    if vref.is_dir():
        for wav in sorted(vref.glob("*.wav")):
            voice_names.add(wav.name)
            payload.append((f"assets/voice_ref/{wav.name}", wav.read_bytes()))
    assert_receipt_current(receipt)

    for dst in PORTABLES + OWN_COPIES:
        # A prior destination's copies, or any other process, may have edited
        # the source since the suite. Each target gets a fresh pre-write proof.
        assert_receipt_current(receipt)
        if not dst.exists():
            print(f"SKIP (missing): {dst}")
            continue
        # The owner's own Mac copy carries his live keys. It is not in
        # PORTABLES and must never be -- so refuse on sight rather than on
        # the list, in case a later edit adds the folder by hand. The first
        # act below is to delete NEVER_SYNC files, which here would mean
        # deleting the man's working keys.
        if (dst / ".KEYED_COPY_DO_NOT_SELL").exists():
            print(f"REFUSING {dst.name}: it carries the keyed-copy marker. "
                  f"This mirror writes {len(SYNC_FILES)} files onto its "
                  f"targets and deletes every private file it finds -- it is "
                  f"for sale copies, not his own.")
            continue
        # An OWN copy is his machine with his keys on it. The files travel;
        # the secrets stay. Deleting them here would log him out of his own
        # channel and his own ElevenLabs account.
        if dst not in OWN_COPIES:
            for secret in NEVER_SYNC:
                tgt = dst / secret
                try:
                    if tgt.exists():
                        tgt.unlink()
                        log.append({"file": secret, "dst": dst.name,
                                    "status": "quarantined"})
                        print(f"QUARANTINED {secret} from {dst.name}")
                except Exception as exc:
                    raise ShipGuardError(
                        f"cannot quarantine {secret} from {dst}: {exc}") from exc
        try:
            for name, data in payload:
                tgt = dst / name
                identical = tgt.is_file() and tgt.read_bytes() == data
                _sync_bytes(tgt, data)
                log.append({"file": name, "dst": dst.name,
                            "status": "identical" if identical else "synced",
                            "hash": hashlib.sha256(data).hexdigest()})
            voice_dir = dst / "assets" / "voice_ref"
            voice_dir.mkdir(parents=True, exist_ok=True)
            for old in sorted(voice_dir.glob("*.wav")):
                if old.name not in voice_names:
                    old.unlink()
                    log.append({"file": f"voice_ref/{old.name}",
                                "dst": dst.name, "status": "pruned"})
        except Exception as exc:
            raise ShipGuardError(f"payload sync failed for {dst}: {exc}") from exc
        # The stamp is generated only after the guard allowed this destination
        # and only after its payload writes finished. It names the exact guard
        # receipt, including an owner override when one was used.
        stamp = stamp_portable(dst, receipt, version=VERSION)
        log.append({"file": VERSION_STAMP_FILE, "dst": dst.name,
                    "status": "stamped", "hash": md5(stamp)})
        print(f"STAMPED {VERSION_STAMP_FILE} v{VERSION} in {dst.name}")
    for target, rel in PACKAGED_DOCS:
        if not target.parent.exists():
            continue
        assert_receipt_current(receipt)
        src = BASE / rel
        if not src.is_file():
            raise ShipGuardError("packaged SOP source is missing: " + rel)
        if target.exists() and md5(src) == md5(target):
            log.append({"file": rel, "dst": str(target), "status": "identical"})
        else:
            _sync_bytes(target, src.read_bytes())
            log.append({"file": rel, "dst": str(target), "status": "synced",
                        "hash": md5(src)})
    out = BASE / "output" / ".sync_log.json"
    try:
        out.write_text(json.dumps({"time": datetime.now().isoformat(timespec="minutes"),
                                   "version": VERSION, "guard": receipt,
                                   "entries": log}, indent=2), encoding="utf-8")
    except Exception as exc:
        raise ShipGuardError(f"sync receipt log could not be saved: {exc}") from exc
    # The tally used to assume every row was a record, so a row that was not
    # killed the run with "string indices must be integers" *after* the log was
    # already on disk: the work was done and nothing was reported. A malformed
    # row is a bug in this file, so it is named as one instead of crashing.
    n_sync, n_stamp, n_rewrite = _tally(log)
    print(f"SYNC DONE: {n_sync} synced, {n_stamp} stamped, "
          f"{n_rewrite} rewritten across "
          f"{len(PORTABLES) + len(OWN_COPIES)} destinations.")
    return 0

def main(argv=None):
    try:
        return _main(argv)
    except ShipGuardError as exc:
        print("SYNC REFUSED: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
