"""Regression tests for terminal render/ship accounting.

The production module is not imported: selected functions are compiled from its
AST, exactly as the surrounding regression suite does. All paths are temporary
and every public ship/queue action is mocked.
"""
from __future__ import annotations

import ast
import asyncio
import contextlib
import copy
from contextlib import contextmanager
import datetime
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parent
TREE = ast.parse((BASE / "main.py").read_text(encoding="utf-8"))
FUNCTIONS = {n.name: n for n in TREE.body
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}

# A mux this suite "writes" is a stand-in for a video with a picture in it, so
# it is sized like one. main.stage_merge refuses a file smaller than
# MIN_SHIP_BYTES (a mux that died mid-write must not reach a ledger, a screen,
# or the channel), and a 10-byte fixture would be refused before any of the
# accounting below is ever exercised.
MERGED_BYTES = 2 * 1024 * 1024


def write_video(path, size=MERGED_BYTES):
    """A finished-file stand-in: real bytes, no ffmpeg needed."""
    with open(str(path), "wb") as fh:
        fh.write(b"test-final")
        fh.truncate(size)
    return str(path)


def compile_functions(names, namespace):
    nodes = [FUNCTIONS[name] for name in names]
    module = ast.Module(body=nodes, type_ignores=[])
    ast.fix_missing_locations(module)
    exec(compile(module, str(BASE / "main.py"), "exec"), namespace)


ASSIGNS = {n.targets[0].id: n for n in TREE.body
           if isinstance(n, ast.Assign) and len(n.targets) == 1
           and isinstance(n.targets[0], ast.Name)}


def compile_constants(names, namespace):
    """Module-level constants a compiled function reads, from the same AST.

    stage_merge splits the gate receipt through merge_teeth_split, which decides
    against MERGE_TRUTH_TEETH. Compiling the function without the table it walks
    turns the door into a NameError, and a door that cannot run is not a pass."""
    module = ast.Module(body=[copy.deepcopy(ASSIGNS[n]) for n in names],
                        type_ignores=[])
    ast.fix_missing_locations(module)
    exec(compile(module, str(BASE / "main.py"), "exec"), namespace)


def terminal_accounting_function():
    """Compile the real post-stage_merge caller block as a small test door."""
    pipeline = FUNCTIONS["run_automation_pipeline"]
    parents = {child: parent for parent in ast.walk(pipeline)
               for child in ast.iter_child_nodes(parent)}
    assignment = next(node for node in ast.walk(pipeline)
                      if isinstance(node, ast.Assign)
                      and any(isinstance(t, ast.Name) and t.id == "_outcome"
                              for t in node.targets))
    container = parents[assignment]
    if not isinstance(container, ast.Try):
        raise AssertionError("terminal block is no longer inside its run guard")
    start = container.body.index(assignment)
    names = [
        "niche", "topic", "voice", "script", "meta", "final_title",
        "final_video_path", "final_audio_path", "upload", "publish_at",
        "run_id", "_mark", "_crew", "_stages", "_time", "fast", "BASE_DIR",
        "sourcer", "scene_videos",
    ]
    args = ast.arguments(posonlyargs=[], args=[ast.arg(arg=n) for n in names],
                         vararg=None, kwonlyargs=[], kw_defaults=[],
                         kwarg=None, defaults=[])
    fn = ast.AsyncFunctionDef(name="terminal_accounting", args=args,
                              body=copy.deepcopy(container.body[start:]),
                              decorator_list=[], returns=None,
                              type_comment=None)
    module = ast.Module(body=[fn], type_ignores=[])
    ast.fix_missing_locations(module)
    ns = {}
    exec(compile(module, str(BASE / "main.py"), "exec"), ns)
    return ns["terminal_accounting"]


class SandboxCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="jojo-ship-accounting-")
        self.root = Path(self.tmp.name)
        self.output = self.root / "output"
        self.output.mkdir()
        self.env = patch.dict(os.environ, {
            "JOJO_TEST": "1",
            "JOJO_STATE_DIR": str(self.root / "state"),
            "JOJO_GATE_UNAVAILABLE": "",
        })
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()


class StageMergeShipTests(SandboxCase):
    def setUp(self):
        super().setUp()
        self.final_video = self.root / "picture.mp4"
        self.final_audio = self.root / "audio.wav"
        write_video(self.final_video)
        self.final_audio.write_bytes(b"test-audio")
        self.probe_seconds = 41.2
        self.probe_rc = 0
        self.probe_err = ""
        self.dark_notes = []
        self.upload_calls = []
        self.auth_calls = []
        self.fire_calls = []
        self.enqueue_calls = []
        self.parks = []
        self.record_calls = []
        self.reel_calls = []
        self.footage_calls = []
        self.park_ok = True
        self.gate = {"verdict": "PASS", "failed": [], "checks": {},
                     "telemetry": {}}
        self.fire_result = {"fired": [], "waiting": ["scheduled"], "failed": []}
        self.upload_result = "vid-immediate"
        self.upload_error = None
        self.upload_rows = []
        self.outbox_state_value = ""
        self.queue_path = self.output / ".ship_queue.jsonl"

        def fake_run(cmd, **kwargs):
            if str(cmd[0]).replace("\\", "/").endswith("ffprobe"):
                # The merge stage now probes the file it just wrote. The seam
                # answers rather than imitates: returncode 0 and a length, which
                # is what a healthy mux reports. Tests that want a torn
                # container or a silent tool replace this seam's behaviour.
                return types.SimpleNamespace(
                    returncode=0, stdout=f"{self.probe_seconds}\n", stderr="")
            write_video(cmd[-1])
            return types.SimpleNamespace(returncode=0, stderr="")

        def fake_upload(*args, **kwargs):
            self.upload_calls.append((args, kwargs))
            if self.upload_error is not None:
                raise self.upload_error
            return self.upload_result

        def fake_auth():
            self.auth_calls.append(True)
            return object()

        def fake_park(*args, **kwargs):
            self.parks.append((args, kwargs))
            self.ns["LAST_SHIP"]["park"] = str(self.output / ".parked" / "run.json")
            return self.park_ok

        def fake_fire(*args, **kwargs):
            self.fire_calls.append((args, kwargs))
            return copy.deepcopy(self.fire_result)

        def sourcing_system():
            return types.SimpleNamespace(
                mark_shipped_for_final=lambda path: self.footage_calls.append(path))

        def thumbnail(*args, **kwargs):
            raise RuntimeError("thumbnail disabled by test")

        # Grabbed before the seam goes in, so the digest helper below is the
        # production one and not a look-alike.
        import upload_engine as _real_ue

        self.modules = {
            "health": types.SimpleNamespace(
                janitor=lambda dry_run=False: (0, [])),
            "sound_engine": types.SimpleNamespace(LAST_TRACK=""),
            "tts_engine": types.SimpleNamespace(VOICE_LANG={}),
            "scout_diet": types.SimpleNamespace(travels_well=lambda topic: (False, "", "")),
            "script_ai": types.SimpleNamespace(cta_goal=lambda: ""),
            "content_gen": types.SimpleNamespace(first_comment=lambda title: ""),
            "qa_engine": types.SimpleNamespace(
                check_final_audio=lambda path: (True, "test")),
            "thumbnail_engine": types.SimpleNamespace(
                render_thumbnail=thumbnail, thumbnail_audit=thumbnail),
            "quality_gate": types.SimpleNamespace(
                evaluate=lambda *a, **kw: copy.deepcopy(self.gate),
                merge_tongue_checks=lambda a, b: {**a, **b}),
            "gates": types.SimpleNamespace(
                all_gates=lambda **kw: {"all_ok": True, "red": [], "results": []},
                gate_summary=lambda results: "green",
                clear_override=lambda: None),
            "failreceipt": types.SimpleNamespace(emit=lambda *a, **kw: None),
            "upload_engine": types.SimpleNamespace(
                get_authenticated_service=fake_auth,
                upload_video=fake_upload,
                load_localizations=lambda path: {},
                connection_status=lambda: ("connected", ""),
                # Forwarded, not imitated: stage_merge imports this name to
                # stamp the bytes it judged into the gate receipt, and a seam
                # that leaves it out makes that leg no-op inside the test while
                # it works on the machine. The digest must be the one the
                # product computes or the binding proves nothing.
                _file_sha256=_real_ue._file_sha256),
            "image_engine": types.SimpleNamespace(
                VideoSourcingSystem=sourcing_system),
            # The Reels leg is a collaborator of the ship exit, not the thing this
            # suite measures, so the function main.py defines is compiled and run for
            # real and only the vendor behind it is seam-ed. Without this the shipped
            # cases would hand a 2MB fake mp4 to Meta; without the compiled function
            # they would die in NameError and read "parked_media" (measured 2026-12-17).
            "reels_engine": types.SimpleNamespace(
                auto_post=lambda path: self.reel_calls.append(path) or "posted: TEST"),
        }
        self.module_patch = patch.dict(sys.modules, self.modules)
        self.module_patch.start()
        # stage_merge's first act is the evidence contract, and this file is about
        # what happens after the merge. The collaborator is seam-ed the way every
        # other one here is -- but the seam enforces the shape the real gate
        # enforces: narration without a `_storyboard` attestation raises the real
        # refusal, so a fixture cannot drift into an unattested script and still
        # reach the ship ledger. The contract itself -- digests, review receipts,
        # changed-title and changed-voice refusals -- is proven end to end by
        # test_storyboard_pipeline.py, and this seam's own teeth are proven below.
        import research_engine as _RE

        def _seam(script, topic=None, title=None, voice=None, metadata=None):
            if (not isinstance(script, list) or not script
                    or any(not isinstance(_l, dict) for _l in script)
                    or not isinstance(script[0].get("_storyboard"), dict)):
                raise RuntimeError(
                    "EVIDENCE REQUIRED: narration has no reviewed storyboard")
            return {}, {"reviewer": "synthetic-test-reviewer"}

        self.storyboard_patch = patch.object(_RE, "require_storyboard", _seam)
        self.storyboard_patch.start()
        self.ns = {
            "__file__": str(BASE / "main.py"),
            "os": os,
            "json": json,
            "contextmanager": contextmanager,
            "OUTPUT_DIR": self.output,
            "BASE_DIR": self.root,
            "LAST_SHIP_VERSION": 1,
            "LAST_SHIP": {"v": 1, "status": "", "park": "", "video_id": ""},
            "LAST_PROVENANCE": {"script": "test"},
            "LAST_HOOK_LAB": {"winner": "", "file": ""},
            "SERIES_CTX": {},
            "_run": fake_run,
            "_archive_finished_video": lambda *a: None,
            "load_uploads": lambda: copy.deepcopy(self.upload_rows),
            "publish_key": lambda path: Path(path).name,
            "outbox_state": lambda key: self.outbox_state_value,
            "chapters_for": lambda path: "",
            "park_ship_with_paper": fake_park,
            "fire_ship_queue": fake_fire,
            "ship_gate_unreadable": lambda *a: False,
            "_record_upload": lambda *a: self.record_calls.append(a),
            "_ship_queue_path": lambda: str(self.queue_path),
            # The merge door files a blind spot when the probe cannot run. It
            # is recorded here so a silent tool is visible to the assertions,
            # never read as a clean verdict.
            "_note_dark": lambda name, why: self.dark_notes.append((name, why)),
        }
        compile_functions([
            "_ship_queue_path", "_ship_queue_locked",
            "_ship_queue_read_unlocked", "_ship_queue_write_unlocked",
            "_ship_queue_read", "_ship_queue_write", "_ship_queue_apply",
            "_enqueue_is_durable", "_ship_row_pending",
            "_settle_ship_queue_row", "_load_ship_state", "_set_ship",
            "_render_outcome", "_park_status", "_render_succeeded", "enqueue_ship",
            "merge_teeth_split", "stage_merge",
            # The ship exit hands the finished file to Reels; compiled with the ship
            # so the sandbox runs the leg the product runs instead of missing a name.
            # Added 2026-12-18 with it: the gate that question asks (the owner's
            # silence window and the queue's own verdict on this file). A loader that
            # copies a caller without the callee turns every ship assertion below
            # into "parked_media", because stage_merge's except handler catches the
            # NameError and reports it as a refused file.
            "_reel_leg", "_reel_leg_block", "_ship_queue_read",
            # The script door resolves a voice label against a voice id before
            # it refuses; a sandbox without the resolver tests a door that no
            # longer exists. Added 2026-12-18 with that fix.
            "_voice_engine", "_voice_tongue", "_voice_door",
            # ...and the question that decides whether a QUEUED row may hand the
            # file to Reels at all: our own daily cap holds YouTube only, an
            # owner-set premiere holds both. Same reason as above -- compiled,
            # not stubbed.
            "_release_waiting",
            # stage_merge's last act is to judge the bytes it just wrote; the
            # sandbox has to carry that door with it or the suite tests a
            # stage that no longer exists.
            "_stub_bytes", "_unwatchable",
            # The two doors stage_merge's ship block calls: the sidecar stamp
            # rides _record_upload/_stamp_upload, and the burst cap is read from
            # the owner number. Compiled, not stubbed -- a sandbox that fakes a
            # door tests a pipeline that does not exist.
            "stamp_ship_sidecar", "burst_cap",
            # The tags door is part of the order, not a courtesy at the call
            # site: measured 2026-12-17, three of the six rows a drain fired
            # went out with tags [] and the upload had no search vocabulary.
            # Compiled with enqueue_ship or the sandbox ships a row the product
            # cannot produce.
            "_ship_tags",
        ], self.ns)
        compile_constants(["SCRIPT_TRUTH_TEETH", "MERGE_TRUTH_TEETH",
                           "MIN_SHIP_BYTES"], self.ns)
        actual_enqueue = self.ns["enqueue_ship"]

        def counted_enqueue(*args, **kwargs):
            self.enqueue_calls.append((args, kwargs))
            return actual_enqueue(*args, **kwargs)

        self.ns["enqueue_ship"] = counted_enqueue

    def tearDown(self):
        self.storyboard_patch.stop()
        self.module_patch.stop()
        super().tearDown()

    def run_stage(self, *, upload, publish_at=None):
        meta = {"title": "Test title", "description": "Test description",
                "tags": ["test"], "categoryId": "22"}
        # The line is attested because stage_merge demands it, not to make the
        # assertion easier: the merge refuses narration that no reviewed
        # storyboard backs, and the accounting under test lives downstream.
        script = [{"section": "hook", "text": "A useful test hook.",
                   "_storyboard": {"topic": "Test topic",
                                   "sha256": "0" * 64, "line": 0}}]
        with contextlib.redirect_stdout(io.StringIO()):
            return asyncio.run(self.ns["stage_merge"](
                "Finance", "Test topic", "test-voice", script, meta,
                "Test title", self.final_video, self.final_audio, upload,
                publish_at, "run", lambda *a, **kw: None,
                lambda *a, **kw: None))

    def queue_rows(self):
        if not self.queue_path.exists():
            return []
        return [json.loads(line) for line in
                self.queue_path.read_text(encoding="utf-8").splitlines() if line]

    def test_scheduled_render_enqueues_once_without_publishing(self):
        outcome = self.run_stage(upload=True, publish_at="2099-01-01T09:00:00")
        self.assertEqual(outcome["status"], "queued")
        self.assertEqual(len(self.enqueue_calls), 1)
        self.assertEqual(len(self.fire_calls), 1)
        self.assertEqual(self.upload_calls, [])
        self.assertEqual(self.auth_calls, [])
        rows = self.queue_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "queued")
        self.assertIs(rows[0]["durable"], True)

    def test_a_shipped_file_is_handed_to_reels_by_the_same_exit(self):
        """PLANTED: the ship shift publishes on both platforms or it publishes half.

        Measured 2026-12-17: `launcher --ship-one` had no Instagram leg anywhere in its
        path -- the batch lanes posted behind a flag and the app from a button, while
        the unattended overnight producer was YouTube-only by construction. The leg is
        now the ship exit's own act, so nothing has to remember to call it.
        """
        outcome = self.run_stage(upload=True)
        self.assertEqual(outcome["status"], "shipped")
        self.assertEqual(self.reel_calls, [outcome["file"]], self.reel_calls)
        self.assertEqual(outcome["reels"], "posted: TEST")

    def test_a_queued_not_yet_public_render_does_not_open_the_reel(self):
        """PLANTED: a scheduled release waits on Instagram too. Posting the reel the
        moment the file is queued would air the video ahead of its own release time."""
        outcome = self.run_stage(upload=True, publish_at="2099-01-01T09:00:00")
        self.assertEqual(outcome["status"], "queued")
        self.assertEqual(self.reel_calls, [], "a video that is not public yet aired")

    def test_immediate_render_enqueues_once_then_ships_and_settles(self):
        outcome = self.run_stage(upload=True)
        self.assertEqual(outcome["status"], "shipped")
        self.assertEqual(outcome["video_id"], "vid-immediate")
        self.assertEqual(len(self.enqueue_calls), 1)
        self.assertEqual(len(self.upload_calls), 1)
        self.assertEqual(self.fire_calls, [])
        rows = self.queue_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "shipped")
        self.assertEqual(rows[0]["video_id"], "vid-immediate")
        self.assertEqual(len(self.record_calls), 1)
        self.assertEqual(len(self.footage_calls), 1)

    def test_enqueue_failure_is_surfaced_and_blocks_public_ship(self):
        self.queue_path = self.root / "missing-parent" / ".ship_queue.jsonl"
        self.ns["_ship_queue_path"] = lambda: str(self.queue_path)
        outcome = self.run_stage(upload=True)
        self.assertEqual(outcome["status"], "failed")
        self.assertIn("FileNotFoundError", outcome["reason"])
        self.assertIn("FileNotFoundError", str(self.parks))
        self.assertEqual(len(self.enqueue_calls), 1)
        self.assertEqual(self.upload_calls, [])
        self.assertEqual(self.auth_calls, [])
        self.assertEqual(self.fire_calls, [])
        self.assertEqual(len(self.parks), 1)
        self.assertFalse(self.queue_path.exists())

    def test_enqueue_fsync_failure_blocks_public_ship(self):
        with patch.object(os, "fsync", side_effect=OSError("disk did not commit")):
            outcome = self.run_stage(upload=True)
        self.assertEqual(outcome["status"], "failed")
        self.assertIn("disk did not commit", outcome["reason"])
        self.assertEqual(self.upload_calls, [])
        self.assertEqual(self.auth_calls, [])
        self.assertFalse(self.queue_rows()[0]["durable"])

    def test_quality_gate_park_is_terminal_and_never_enqueues_or_uploads(self):
        # A TRUTH tooth, not an invented one: the door parks on the names in
        # MERGE_TRUTH_TEETH, so "truth:test" would be a shape complaint and ship.
        self.gate = {"verdict": "FAIL", "failed": ["evidence"],
                     "checks": {}, "telemetry": {}}
        outcome = self.run_stage(upload=True)
        self.assertEqual(outcome["status"], "parked_media")
        self.assertIn("quality-gate FAIL", outcome["reason"])
        self.assertEqual(len(self.parks), 1)
        self.assertEqual(self.enqueue_calls, [])
        self.assertEqual(self.upload_calls, [])
        self.assertEqual(self.fire_calls, [])

    def test_a_file_under_its_own_bar_ships_with_the_shortfall_recorded(self):
        # Measured 2026-12-16, twice, in opposite directions. The swing short
        # scored 62 against a bar of 70 and went public on a FAIL receipt that
        # named only opinions -- and the fix tried that same day (adding "bar"
        # to MERGE_TRUTH_TEETH) had to be taken back out, because the bar is the
        # score against its own floor: making it fatal converts every scoring
        # miscalibration into a locked channel, which is the 21-day drought
        # test_park_resume.py records (11 finished videos parked on
        # ['hook_30s','twist','action_floor','bar:66<70']). So the floor
        # REPORTS and never holds the door, and what it must not do is disappear:
        # the shipped file's own receipt keeps the shortfall and the FAIL that
        # came with it, so the repair lane and the view ledger can read it.
        self.gate = {"verdict": "FAIL", "failed": ["bar:62<70"],
                     "checks": {}, "telemetry": {}, "score": 62, "bar": 70}
        _fatal, _reported = self.ns["merge_teeth_split"](["bar:62<70"])
        self.assertEqual(_fatal, [], "the bar carries no veto")
        self.assertEqual(_reported, ["bar:62<70"])
        outcome = self.run_stage(upload=True)
        self.assertEqual(outcome["status"], "shipped", str(outcome)[:150])
        self.assertEqual(self.parks, [])
        _rcpts = sorted(self.root.glob("**/*.gate.json"))
        self.assertEqual(len(_rcpts), 1, [str(p) for p in _rcpts])
        _rcpt = json.loads(_rcpts[0].read_text(encoding="utf-8"))
        self.assertIn("bar:62<70", _rcpt["failed"],
                      "the ship laundered the score out of its own receipt")
        self.assertEqual(_rcpt["verdict"], "FAIL")
        _bound = Path(str(_rcpts[0])[:-len(".gate.json")] + ".mp4")
        self.assertEqual(str(_rcpt.get("video_sha256") or ""),
                         __import__("hashlib").sha256(
                             _bound.read_bytes()).hexdigest(),
                         "the receipt binds bytes it never read")

    def test_shape_complaints_alone_still_ship_a_file_whose_claims_tie(self):
        # The other half of the law, kept on purpose: the 2026-12-16 drought rule
        # says four opinions about writing must not kill a finished video. Only
        # the floor, the truth teeth and the file itself decide.
        self.gate = {"verdict": "FAIL",
                     "failed": ["hook_30s", "twist", "action_floor",
                                "hook:50<70 (rework the method line)"],
                     "checks": {}, "telemetry": {}}
        outcome = self.run_stage(upload=True)
        self.assertEqual(outcome["status"], "shipped", str(outcome)[:150])
        self.assertEqual(self.parks, [])

    def test_a_park_that_carries_bytes_is_never_called_a_script_park(self):
        # 2026-12-16, shift 12: a finished 40-second video was parked by the
        # merge gate and labelled "parked_script". Autopilot reads that label as
        # "no media exists", replanned the topic, and the film was thrown away.
        # The label must state the fact: a file is on disk, so the upload leg
        # owns the retry (--retry-parked) and not the writer.
        self.gate = {"verdict": "FAIL", "failed": ["no_repeat"],
                     "checks": {}, "telemetry": {}}
        outcome = self.run_stage(upload=True)
        self.assertTrue(Path(outcome["file"]).exists(),
                        "the fixture renders a file before it parks")
        self.assertEqual(outcome["status"], "parked_media")
        self.assertEqual(self.ns["_park_status"](True, ""), "parked_script")
        self.assertEqual(
            self.ns["_park_status"](True, str(Path(outcome["file"]).parent
                                              / "never-rendered.mp4")),
            "parked_script")
        self.assertEqual(self.ns["_park_status"](False, outcome["file"]),
                         "failed")

    def test_park_write_failure_is_failed_not_parked_success(self):
        self.gate = {"verdict": "FAIL", "failed": ["evidence"],
                     "checks": {}, "telemetry": {}}
        self.park_ok = False
        outcome = self.run_stage(upload=True)
        self.assertEqual(outcome["status"], "failed")
        self.assertEqual(self.enqueue_calls, [])
        self.assertEqual(self.upload_calls, [])

    def test_shape_only_gate_fail_ships_the_paid_render(self):
        # 2026-12-16: the live build was parked on ['hook_30s', 'twist',
        # 'action_floor', 'hook:50<70'] — four opinions, zero facts. The door
        # that judges shape must report it, not eat the video.
        self.gate = {"verdict": "FAIL",
                     "failed": ["hook_30s", "twist", "action_floor",
                                "hook:50<70 (rework the method line)"],
                     "checks": {}, "telemetry": {}}
        outcome = self.run_stage(upload=True)
        self.assertEqual(outcome["status"], "shipped")
        self.assertEqual(outcome["video_id"], "vid-immediate")
        self.assertEqual(self.parks, [])
        self.assertEqual(len(self.upload_calls), 1)

    def test_one_truth_tooth_in_a_shape_pile_still_parks(self):
        # Shape forgiveness must not become a loophole: a clean-looking pile that
        # carries a dead microphone stays fatal.
        self.gate = {"verdict": "FAIL",
                     "failed": ["hook_30s", "audio: NOT MEASURED"],
                     "checks": {}, "telemetry": {}}
        outcome = self.run_stage(upload=True)
        self.assertEqual(outcome["status"], "parked_media")
        self.assertIn("quality-gate FAIL", outcome["reason"])
        self.assertEqual(self.upload_calls, [])

    def test_local_only_success_never_enqueues_or_uploads(self):
        outcome = self.run_stage(upload=False)
        self.assertEqual(outcome["status"], "rendered_locally")
        self.assertTrue(Path(outcome["file"]).exists())
        self.assertEqual(self.enqueue_calls, [])
        self.assertEqual(self.upload_calls, [])
        self.assertEqual(self.fire_calls, [])

    def test_empty_direct_video_id_falls_back_to_queued_not_shipped(self):
        self.upload_result = ""
        outcome = self.run_stage(upload=True)
        self.assertEqual(outcome["status"], "queued")
        self.assertEqual(len(self.enqueue_calls), 1)
        self.assertEqual(len(self.upload_calls), 1)
        self.assertEqual(self.record_calls, [])
        self.assertEqual(self.footage_calls, [])
        self.assertEqual(self.queue_rows()[0]["status"], "queued")

    def test_thumbnail_403_without_a_video_id_never_certifies_shipping(self):
        self.upload_error = RuntimeError("thumbnail 403 after unknown insert result")
        outcome = self.run_stage(upload=True)
        self.assertEqual(outcome["status"], "queued")
        self.assertEqual(outcome["video_id"], "")
        self.assertEqual(self.record_calls, [])
        self.assertEqual(self.footage_calls, [])
        self.assertEqual(self.queue_rows()[0]["status"], "queued")

    def test_shipped_outbox_without_an_id_is_parked_not_given_a_fake_id(self):
        self.outbox_state_value = "shipped"
        outcome = self.run_stage(upload=True)
        self.assertEqual(outcome["status"], "parked_media")
        self.assertIn("no video id", outcome["reason"])
        self.assertEqual(outcome["video_id"], "")
        self.assertEqual(self.upload_calls, [])
        self.assertEqual(self.record_calls, [])

    def test_real_run_id_duplicate_reuses_the_actual_video_id(self):
        self.upload_rows = [{"run_id": "run_final.mp4", "id": "vid-existing"}]
        outcome = self.run_stage(upload=True)
        self.assertEqual(outcome["status"], "shipped")
        self.assertEqual(outcome["video_id"], "vid-existing")
        self.assertEqual(self.upload_calls, [])
        self.assertEqual(self.queue_rows()[0]["video_id"], "vid-existing")

    def test_unattested_narration_refuses_the_merge_and_books_nothing(self):
        # The seam above is only worth having if it can say NO. Without it every
        # row in this class would pass on a script no human ever reviewed, which
        # is the exact hole the evidence tooth was cut for.
        meta = {"title": "Test title", "description": "Test description",
                "tags": ["test"], "categoryId": "22"}
        script = [{"section": "hook", "text": "A useful test hook."}]
        with contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(RuntimeError) as caught:
                asyncio.run(self.ns["stage_merge"](
                    "Finance", "Test topic", "test-voice", script, meta,
                    "Test title", self.final_video, self.final_audio, True,
                    None, "run", lambda *a, **kw: None,
                    lambda *a, **kw: None))
        self.assertIn("narration has no reviewed storyboard", str(caught.exception))
        self.assertEqual(self.enqueue_calls, [])
        self.assertEqual(self.upload_calls, [])
        self.assertEqual(self.fire_calls, [])
        self.assertEqual(self.queue_rows(), [])
        # stage_merge writes its own file through the fake ffmpeg, so the absence
        # of run_final.mp4 proves the refusal happened BEFORE the merge was paid
        # for -- not after a render that then got thrown away.
        self.assertFalse((self.output / "run_final.mp4").exists())

    # ---- the merge judges its own bytes -----------------------------------
    # ffmpeg exiting 0 is its opinion about the command line. Every test above
    # runs on a fake ffmpeg that always succeeds; these three run on one that
    # writes nothing, writes garbage, or cannot be asked.

    def _mux_writing(self, payload):
        def _fake(cmd, **kwargs):
            if str(cmd[0]).replace("\\", "/").endswith("ffprobe"):
                return types.SimpleNamespace(returncode=self.probe_rc,
                                             stdout=f"{self.probe_seconds}\n",
                                             stderr=self.probe_err)
            with open(cmd[-1], "wb") as fh:
                if payload is not None:
                    fh.write(payload)
            return types.SimpleNamespace(returncode=0, stderr="")
        return _fake

    def test_a_mux_that_wrote_no_picture_books_nothing(self):
        """A 0-byte final is the worst thing this machine can believe it made:
        the ledger, the scoreboard and the channel all take it as a video."""
        self.ns["_run"] = self._mux_writing(b"")
        with self.assertRaises(RuntimeError) as caught:
            self.run_stage(upload=True)
        self.assertIn("no watchable video", str(caught.exception))
        self.assertIn("0 bytes", str(caught.exception))
        self.assertEqual([], self.upload_calls)
        self.assertEqual([], self.enqueue_calls)
        self.assertEqual([], self.fire_calls)
        self.assertEqual([], self.record_calls)
        self.assertEqual("", self.ns["LAST_SHIP"]["status"])
        self.assertEqual([], self.queue_rows())

    def test_a_partial_mux_is_not_a_finished_run(self):
        self.ns["_run"] = self._mux_writing(b"x" * (600 * 1024))
        with self.assertRaises(RuntimeError) as caught:
            self.run_stage(upload=True)
        self.assertIn("no watchable video", str(caught.exception))
        self.assertEqual([], self.upload_calls)

    def test_a_torn_container_never_ships(self):
        """3 MB of bytes that ffprobe refuses: a mux killed mid-write leaves
        exactly this, and the file looks real to anything counting them."""
        self.probe_rc = 1
        self.probe_err = ("[mov,mp4,m4a,3gp,3g2,mj2 @ 0x1] "
                          "moov atom not found")
        self.ns["_run"] = self._mux_writing(b"x" * MERGED_BYTES)
        with self.assertRaises(RuntimeError) as caught:
            self.run_stage(upload=True)
        self.assertIn("not a readable container", str(caught.exception))
        self.assertIn("moov atom not found", str(caught.exception))
        self.assertEqual([], self.upload_calls)

    def test_a_hollow_container_never_ships(self):
        """The probe answers, and it says there is nothing on the timeline."""
        self.probe_seconds = 0.0
        self.ns["_run"] = self._mux_writing(b"x" * MERGED_BYTES)
        with self.assertRaises(RuntimeError) as caught:
            self.run_stage(upload=True)
        self.assertIn("0.00s of picture", str(caught.exception))
        self.assertEqual([], self.upload_calls)

    def test_a_silent_probe_is_a_blind_spot_and_not_a_refusal(self):
        """A laptop without ffprobe must still ship the video it really
        rendered -- but it must say out loud that a door never looked."""
        def _no_tool(cmd, **kwargs):
            if str(cmd[0]).replace("\\", "/").endswith("ffprobe"):
                raise FileNotFoundError("ffprobe")
            write_video(cmd[-1])
            return types.SimpleNamespace(returncode=0, stderr="")
        self.ns["_run"] = _no_tool
        outcome = self.run_stage(upload=True)
        self.assertIsNotNone(outcome)
        self.assertEqual(["merge-probe"], [n for n, _w in self.dark_notes])
        self.assertIn("not installed", self.dark_notes[0][1])
        self.assertEqual(1, len(self.upload_calls))

class ShipQueueDurabilityTests(SandboxCase):
    def setUp(self):
        super().setUp()
        self.path = self.output / ".ship_queue.jsonl"
        self.ns = {"os": os, "json": json, "contextmanager": contextmanager,
                   "_ship_queue_path": lambda: str(self.path)}
        compile_functions([
            "_ship_queue_locked", "_ship_queue_read_unlocked",
            "_ship_queue_write_unlocked", "_ship_queue_read",
            "_ship_queue_write", "_ship_queue_apply",
        ], self.ns)

    def row(self, name, status="queued"):
        return {"file": f"{name}.mp4", "ordered_at": f"2026-11-24T10:00:{name}",
                "status": status, "durable": True}

    def test_atomic_replace_failure_keeps_the_previous_queue(self):
        original = self.row("1")
        self.assertTrue(self.ns["_ship_queue_write"]([original]))
        before = self.path.read_bytes()
        with patch.object(os, "replace", side_effect=OSError("disk refused")):
            self.assertFalse(self.ns["_ship_queue_write"]([self.row("2")]))
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.path.parent.glob(".ship_queue-*.tmp")), [])

    def test_sweep_merge_preserves_an_order_added_after_its_snapshot(self):
        first = self.row("1")
        self.assertTrue(self.ns["_ship_queue_write"]([first]))
        self.assertTrue(self.ns["_ship_queue_apply"]([
            (("2026-11-24T10:00:1", "1.mp4"),
             dict(first, status="shipped", video_id="vid-real"))], prune=False))
        rows = self.ns["_ship_queue_read"]()
        self.assertEqual([row["file"] for row in rows], ["1.mp4"])
        self.assertEqual(rows[0]["video_id"], "vid-real")
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(self.row("2")) + "\n")
        self.assertTrue(self.ns["_ship_queue_apply"]([
            (("2026-11-24T10:00:1", "1.mp4"), first)]))
        self.assertEqual([row["file"] for row in self.ns["_ship_queue_read"]()],
                         ["1.mp4", "2.mp4"])

    def test_corrupt_queue_is_not_silently_rewritten_as_empty(self):
        self.path.write_text('{"file":"kept.mp4"}\n{broken', encoding="utf-8")
        before = self.path.read_bytes()
        self.assertFalse(self.ns["_ship_queue_apply"]([
            (("", "kept.mp4"), self.row("1", "shipped"))]))
        self.assertEqual(self.path.read_bytes(), before)


class VoidPileTests(SandboxCase):
    """Owner law chosen 2026-12-18: "ship IG, never void YT quietly".

    A void used to be one word in one file. The film's own record kept saying
    "queued" (measured: five finals in that state at once, none of them going
    anywhere), the ledger buried the reason beside quiet-hours notes, and no
    sweep ever looked at the pile again. These tests hold the three traces and
    the working of the pile -- and the one thing that must NOT happen: the
    machine reversing a void he signed by eye.
    """

    def setUp(self):
        super().setUp()
        self.receipts = []
        self.ns = {"os": os, "json": json, "print": lambda *a, **k: None}
        compile_constants(["SHIP_ROW_MAX_AGE_H", "VOID_REEARN_AFTER_H",
                           "VOID_REEARN_TRIES", "OWNER_VOID_STATUSES"],
                          self.ns)
        compile_functions(["_void_kind", "_void_ship_row", "_re_earn_voids",
                           "_reconcile_void_sidecars", "stamp_ship_sidecar",
                           "_row_fit_now"], self.ns)

    def film(self, name, tags=("travel",), verdict="PASS", hours_ago=1.0,
             sidecar=None, voided_by=None, status="queued", extra=None):
        """A final with its gate receipt and its own record, on disk for real."""
        fp = self.output / f"{name}_final.mp4"
        write_video(fp)
        (self.output / f"{name}_final.gate.json").write_text(json.dumps(
            {"verdict": verdict, "failed": [], "checks": {}}), encoding="utf-8")
        _up = {"status": "queued", "video_id": ""} if sidecar is None else sidecar
        (fp.with_name(fp.name + ".meta.json")).write_text(json.dumps(
            {"title": name, "upload": _up}), encoding="utf-8")
        row = {"file": str(fp), "title": name, "tags": list(tags),
               "ordered_at": (datetime.datetime.now() - datetime.timedelta(
                   hours=hours_ago)).isoformat(timespec="seconds"),
               "status": status}
        if voided_by:
            row["voided_by"] = voided_by
        row.update(extra or {})
        return row

    def _emit(self):
        return types.SimpleNamespace(
            emit=lambda provider, error, fallback="", seconds=-1.0, extra="":
            self.receipts.append((provider, str(error), str(extra))))

    def run_void(self, rows):
        with patch.dict(sys.modules, {"failreceipt": self._emit()}):
            return self.ns["_re_earn_voids"](rows)

    def test_a_void_is_written_into_the_film_s_own_record(self):
        """PLANTED: the old door wrote _r["status"] and nothing else, so a film
        nobody would upload kept reading {"status": "queued"} to every reader of
        its sidecar."""
        row = self.film("voided_once")
        with patch.dict(sys.modules, {"failreceipt": self._emit()}):
            self.assertTrue(self.ns["_void_ship_row"](
                row, "voided-unfit", "the order carries no search vocabulary",
                "door"))
        side = json.loads(Path(row["file"] + ".meta.json").read_text(
            encoding="utf-8"))
        self.assertEqual("voided-unfit", side["upload"]["status"])
        self.assertIn("search vocabulary", side["upload"]["reason"])
        self.assertEqual("", side["upload"]["video_id"])
        self.assertEqual([("ship-void", "voided-unfit: voided_once")],
                         [(p, e) for p, e, _x in self.receipts])
        self.assertEqual("door", row["voided_by"])
        self.assertTrue(row["re_earn"])
        self.assertTrue(row["voided_at"])

    def test_an_owner_void_is_never_re_earned_by_the_machine(self):
        """His eye is not arithmetic: a film he pulled off the lane by frame
        review stays out even when today's doors would happily sign it."""
        row = self.film("he_pulled_it", status="voided-visual",
                        hours_ago=72, extra={"voided_at": (
                            datetime.datetime.now() - datetime.timedelta(
                                hours=30)).isoformat(timespec="seconds")})
        out = self.run_void([row])
        self.assertEqual("voided-visual", row["status"])
        self.assertEqual([], out["re_earned"])
        self.assertEqual(1, out["held"])
        self.assertEqual("owner", self.ns["_void_kind"](row))

    def test_a_door_void_whose_bytes_now_pass_is_re_issued(self):
        """Re-earning means a new order, not a relabelled old one: the 12h age
        cap is the guard, so an order that merely flips back must be re-signed."""
        old = (datetime.datetime.now() - datetime.timedelta(hours=30))
        row = self.film("mended", status="voided-unfit", hours_ago=72,
                        extra={"voided_at": old.isoformat(timespec="seconds"),
                               "hold_reason": "refused at the ship door: tags"})
        out = self.run_void([row])
        self.assertEqual(["mended"], out["re_earned"])
        self.assertEqual("queued", row["status"])
        self.assertEqual(1, row["re_earned"])
        self.assertNotIn("hold_reason", row)
        self.assertNotEqual(old.isoformat(timespec="seconds"),
                            row["ordered_at"])
        self.assertTrue(self.ns["_row_fit_now"](row)[0])

    def test_a_door_void_younger_than_the_interval_waits(self):
        """One sweep per six hours: re-reading bytes on every sweep would turn
        the pile into a spinner instead of a queue."""
        row = self.film("too_fresh", status="voided-unfit", hours_ago=72,
                        extra={"voided_at": datetime.datetime.now().isoformat(
                            timespec="seconds")})
        self.assertEqual(1, self.run_void([row])["held"])
        self.assertEqual("voided-unfit", row["status"])

    def test_the_interval_runs_from_the_last_re_read(self):
        """PLANTED: an old void with no voided_at (the legacy rows) fell back to
        its order date, so every sweep in the day spent a check and the pile hit
        its three refusals inside an hour. The clock starts at what the machine
        last did with the row."""
        row = self.film("legacy_void", tags=(), status="voided-unfit",
                        hours_ago=72, extra={"void_last_checked": (
                            datetime.datetime.now()
                            - datetime.timedelta(hours=8)).isoformat(
                                timespec="seconds")})
        self.run_void([row])          # 8h since the last look: check spent
        self.assertEqual(1, row["void_tries"])
        out = self.run_void([row])     # an hour later: wait, do not spend
        self.assertEqual(1, out["held"])
        self.assertEqual(1, row["void_tries"])

    def test_a_door_void_that_keeps_refusing_ends_loudly(self):
        """PLANTED: voids were terminal and invisible at once -- forever queued
        in the file, never worked. Three honest refusals now close the order and
        say so, in the row, in the film record, in the ledger."""
        row = self.film("refused_three", tags=(), status="voided-unfit",
                        hours_ago=72,
                        extra={"voided_at": (datetime.datetime.now()
                                             - datetime.timedelta(
                                                 hours=30)).isoformat(
                                                 timespec="seconds")})
        names = []
        for _ in range(3):
            _old = (datetime.datetime.now()
                    - datetime.timedelta(hours=30)).isoformat(
                        timespec="seconds")
            row["voided_at"] = _old
            row["void_last_checked"] = _old
            out = self.run_void([row])
            names.append(dict(row))
        self.assertEqual([1, 2, 3], [n.get("void_tries") for n in names])
        self.assertEqual("abandoned", row["status"])
        self.assertIn("abandoned after 3 re-reads", row["hold_reason"])
        side = json.loads(Path(row["file"] + ".meta.json").read_text(
            encoding="utf-8"))
        self.assertEqual("abandoned", side["upload"]["status"])
        self.assertIn(["ship-void", "abandoned: refused_three"],
                      [[p, e] for p, e, _x in self.receipts])
        # An abandoned film is still not publishable: the queue word holds it.
        self.assertNotIn(row["status"], ("queued", "shipped"))

    def test_a_record_saying_queued_with_no_order_is_corrected(self):
        """The silent void, repaired from the queue's truth -- and only there:
        a film that really has an id is believed over the queue word."""
        stuck = self.film("stuck_queued", status="voided-unfit",
                          sidecar={"status": "queued", "video_id": ""},
                          extra={"hold_reason": "no search vocabulary"})
        shipped = self.film("really_out", status="voided-unfit",
                            sidecar={"status": "shipped", "video_id": "vid-9"})
        with patch.dict(sys.modules, {"failreceipt": self._emit()}):
            self.assertEqual(1, self.ns["_reconcile_void_sidecars"](
                [stuck, shipped]))
        self.assertIn(["ship-void", "silent voids corrected: 1"],
                      [[p, e] for p, e, _x in self.receipts])
        self.assertEqual("voided-unfit", json.loads(Path(
            stuck["file"] + ".meta.json").read_text(
                encoding="utf-8"))["upload"]["status"])
        self.assertEqual({"status": "shipped", "video_id": "vid-9"},
                         json.loads(Path(shipped["file"] + ".meta.json")
                                    .read_text(encoding="utf-8"))["upload"])

    def test_the_ship_door_voids_through_the_three_trace_writer(self):
        """Static tooth: fire_ship_queue must void through _void_ship_row.
        A direct row["status"] assignment is the bug that came back twice."""
        body = ast.dump(FUNCTIONS["fire_ship_queue"])
        self.assertIn("_void_ship_row", body)
        src = (BASE / "main.py").read_text(encoding="utf-8", errors="replace")
        fire = src[src.index("def fire_ship_queue"):
                   src.index("def sweep_ships")]
        self.assertNotIn('_r["status"] = "voided', fire)
        self.assertIn('"voids": _voidwork', fire)
        # The named door exists and is read-only: no lock, no upload call.
        door = ast.dump(FUNCTIONS["work_void_pile"])
        for banned in ("upload_video", "try_claim_run", "auto_post"):
            self.assertNotIn(banned, door)
        self.assertIn("_re_earn_voids", door)


class TerminalAccountingTests(SandboxCase):
    def setUp(self):
        super().setUp()
        self.ns = {}
        compile_functions(["_render_succeeded"], self.ns)
        self.account = terminal_accounting_function()
        self.wallet_calls = []
        self.sli_calls = []
        self.crew_calls = []
        self.used_titles = []
        self.used_lines = []
        self.footage_calls = []
        self.release_calls = []
        self.outcome = None

        async def stage_merge(*args, **kwargs):
            return copy.deepcopy(self.outcome)

        self.sli_module = types.SimpleNamespace(
            record_render=lambda **kw: self.sli_calls.append(kw) or {
                "current_sli": 1.0, "budget_remaining_pct": 100.0,
                "freeze": False, "freeze_reason": ""},
            budget_status=lambda: {},
            is_frozen=lambda: False)
        self.modules = {
            "error_budget": self.sli_module,
            "content_gen": types.SimpleNamespace(
                action_scores=lambda script: [1] * len(script),
                specificity_scores=lambda script: [1] * len(script)),
            "proc": types.SimpleNamespace(
                release_run=lambda: self.release_calls.append(True)),
        }
        self.module_patch = patch.dict(sys.modules, self.modules)
        self.module_patch.start()
        self.ns.update({
            "stage_merge": stage_merge,
            "_wallet_note": lambda *a: self.wallet_calls.append(a),
            "_crew": lambda *a: self.crew_calls.append(a),
            "save_used_title": lambda title: self.used_titles.append(title),
            "save_used_lines": lambda lines: self.used_lines.append(lines),
            "sourcer": types.SimpleNamespace(
                _mark_shipped=lambda paths: self.footage_calls.append(paths)),
            "OUTPUT_DIR": self.output,
            "datetime": datetime.datetime,
            "os": os,
            "_t0": time.time(),
        })
        # The learning stream is only fed by a run that actually holds a video
        # (main.py checks _stub_bytes on the finished file), so the compiled
        # block needs that door in its own globals.
        compile_functions(["_stub_bytes"], self.ns)
        compile_constants(["MIN_SHIP_BYTES"], self.ns)
        self.account.__globals__.update(self.ns)

    def tearDown(self):
        self.module_patch.stop()
        super().tearDown()

    def run_accounting(self, status, reason=""):
        final = self.output / "run_final.mp4"
        write_video(final)
        self.outcome = {"file": str(final), "status": status, "reason": reason,
                        "video_id": "vid" if status == "shipped" else "",
                        "park": "park" if status == "parked_script" else ""}
        kwargs = {
            "niche": "Finance", "topic": "Test topic", "voice": "test",
            "script": [{"section": "hook", "text": "Test hook"}],
            "meta": {"title": "Test title", "description": "d", "tags": []},
            "final_title": "Test title", "final_video_path": str(final),
            "final_audio_path": str(self.root / "audio.wav"),
            "upload": status != "rendered_locally", "publish_at": None,
            "run_id": "run", "_mark": lambda *a, **kw: None,
            "_crew": lambda *a: self.crew_calls.append(a),
            "_stages": {}, "_time": time, "fast": False, "BASE_DIR": self.root,
            "sourcer": self.ns["sourcer"],
            "scene_videos": {"s1": [str(self.root / "clip.mp4")]},
        }
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            result = asyncio.run(self.account(**kwargs))
        return result, stdout.getvalue()

    def test_gate_parked_output_is_never_wallet_or_sli_shipped(self):
        result, printed = self.run_accounting("parked_script", "quality-gate FAIL")
        self.assertIsNone(result)
        self.assertEqual(self.wallet_calls[-1][-1], "parked_script")
        self.assertFalse(self.sli_calls[-1]["success"])
        self.assertFalse(self.sli_calls[-1]["metadata"]["uploaded"])
        self.assertEqual(self.sli_calls[-1]["metadata"]["ship_status"],
                         "parked_script")
        self.assertEqual(self.used_titles, [])
        self.assertEqual(self.used_lines, [])
        self.assertEqual(self.footage_calls, [])
        self.assertIn("PIPELINE PARKED", printed)
        self.assertNotIn("PIPELINE COMPLETE", printed)
        self.assertIn("parked_script: quality-gate FAIL",
                      (self.output / ".last_error.txt").read_text(encoding="utf-8"))

    def test_local_only_success_stays_local(self):
        result, printed = self.run_accounting("rendered_locally")
        self.assertIsNotNone(result)
        self.assertEqual(self.wallet_calls[-1][-1], "rendered_locally")
        self.assertTrue(self.sli_calls[-1]["success"])
        self.assertFalse(self.sli_calls[-1]["metadata"]["uploaded"])
        self.assertEqual(self.used_titles, ["Test title"])
        self.assertEqual(self.footage_calls, [])
        self.assertIn("PIPELINE COMPLETE", printed)
        self.assertTrue((self.output / ".last_error.txt").read_text(
            encoding="utf-8").endswith(" ok (rendered_locally)"))

    def test_queued_render_succeeds_but_is_not_shipped(self):
        result, printed = self.run_accounting("queued", "scheduled")
        self.assertIsNotNone(result)
        self.assertEqual(self.wallet_calls[-1][-1], "queued")
        self.assertTrue(self.sli_calls[-1]["success"])
        self.assertFalse(self.sli_calls[-1]["metadata"]["uploaded"])
        self.assertEqual(self.sli_calls[-1]["metadata"]["ship_status"], "queued")
        self.assertEqual(self.used_titles, ["Test title"])
        self.assertEqual(self.footage_calls, [])
        self.assertIn("PIPELINE QUEUED", printed)
        self.assertNotIn("PIPELINE COMPLETE", printed)
        self.assertTrue((self.output / ".last_error.txt").read_text(
            encoding="utf-8").endswith(" ok (queued)"))

    def test_only_shipped_outcome_marks_uploaded_and_footage(self):
        result, _ = self.run_accounting("shipped")
        self.assertIsNotNone(result)
        self.assertTrue(self.sli_calls[-1]["success"])
        self.assertTrue(self.sli_calls[-1]["metadata"]["uploaded"])
        self.assertEqual(self.sli_calls[-1]["metadata"]["ship_status"], "shipped")
        self.assertEqual(len(self.footage_calls), 1)
        self.assertTrue((self.output / ".last_error.txt").read_text(
            encoding="utf-8").endswith(" ok (shipped)"))

    def test_enqueue_failure_is_failure_in_every_accounting_consumer(self):
        result, printed = self.run_accounting("failed", "OSError: queue refused")
        self.assertIsNone(result)
        self.assertEqual(self.wallet_calls[-1][-1], "failed")
        self.assertFalse(self.sli_calls[-1]["success"])
        self.assertFalse(self.sli_calls[-1]["metadata"]["uploaded"])
        self.assertEqual(self.sli_calls[-1]["metadata"]["error"],
                         "OSError: queue refused")
        self.assertEqual(self.used_titles, [])
        self.assertEqual(self.footage_calls, [])
        self.assertIn("PIPELINE FAILED", printed)
        self.assertIn("failed: OSError: queue refused",
                      (self.output / ".last_error.txt").read_text(encoding="utf-8"))

    def test_terminal_crew_checkpoint_cannot_trigger_second_upload(self):
        self.run_accounting("queued", "scheduled")
        self.assertEqual(len(self.crew_calls), 1)
        context = self.crew_calls[0][1]
        self.assertIs(context["upload"], False)
        self.assertEqual(context["ship_status"], "queued")
        self.assertIs(context["shipped"], False)


class BatchFileStatusTests(SandboxCase):
    def test_batch_file_uses_canonical_terminal_status(self):
        ns = {"LAST_SHIP": {"status": "", "park": "", "video_id": ""}}
        ns["_set_ship"] = lambda **kw: (ns["LAST_SHIP"].update(kw), True)[1]
        compile_functions(["batch_file", "_reel_leg", "_reel_leg_block",
                           "_ship_queue_read", "_voice_engine", "_voice_tongue", "_voice_door"], ns)

        async def pipeline(niche, topic, *args, **kwargs):
            ns["LAST_SHIP"].update(status=topic, park="", video_id="")
            return "final.mp4"

        ns["run_automation_pipeline"] = pipeline
        for topic, delivered in (("rendered_locally", True), ("local", True),
                                 ("queued", False), ("parked_script", False)):
            with self.subTest(status=topic):
                tasks = self.root / f"{topic}.json"
                tasks.write_text(json.dumps([{"topic": topic}]), encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    summary = asyncio.run(ns["batch_file"](str(tasks), {}))
                self.assertTrue(summary["valid"])
                self.assertEqual(bool(summary["done"]), delivered)
                self.assertEqual(bool(summary["failed"]), not delivered)


class BatchStatusTests(SandboxCase):
    def test_canonical_local_counts_but_queued_never_counts_as_shipped(self):
        ns = {}
        compile_functions(["night_exit_code", "batch_exit_code"], ns)
        local = [{"output": "final.mp4", "status": "rendered_locally", "upload": False}]
        queued = [{"output": "final.mp4", "status": "queued", "upload": True}]
        legacy = [{"output": "final.mp4", "status": "local", "upload": False}]
        self.assertEqual(ns["batch_exit_code"](local, False, "test"), 0)
        self.assertEqual(ns["batch_exit_code"](legacy, False, "test"), 0)
        self.assertEqual(ns["batch_exit_code"](queued, True, "test"), 1)
        self.assertEqual(ns["batch_exit_code"](queued, False, "test"), 1)


class SidecarShipStampTests(SandboxCase):
    """The file's own record has to follow the ledger. Measured 2026-12-16.

    The queue fired xiBT0-j8Br8, .uploads.json read "public", and the mp4's
    sidecar still read {"status": "queued", "video_id": ""} -- only the direct
    render path stamped it. Every reader downstream (phone console, archive, the
    next re-upload of the same topic) trusts that file, so a shipped video was
    filed as one that never left the shop.
    """

    def _ns(self):
        ns = {"os": os, "json": json}
        compile_functions(["stamp_ship_sidecar"], ns)
        return ns

    def test_the_sidecar_says_shipped_with_the_id_the_channel_has(self):
        ns = self._ns()
        with tempfile.TemporaryDirectory() as td:
            vid = Path(td) / "x_final.mp4"
            vid.write_bytes(b"")
            side = Path(str(vid) + ".meta.json")
            side.write_text(json.dumps(
                {"title": "T", "upload": {"status": "queued", "video_id": ""}}),
                encoding="utf-8")
            self.assertTrue(ns["stamp_ship_sidecar"](str(vid), "shipped", "abc123"))
            got = json.loads(side.read_text(encoding="utf-8"))
            self.assertEqual(got["upload"], {"status": "shipped",
                                             "video_id": "abc123"})
            self.assertEqual(got["title"], "T",
                             "a stamp updates the record, it never rewrites it")

    def test_a_video_without_a_sidecar_gets_no_invented_one(self):
        ns = self._ns()
        with tempfile.TemporaryDirectory() as td:
            vid = Path(td) / "y_final.mp4"
            vid.write_bytes(b"")
            self.assertFalse(ns["stamp_ship_sidecar"](str(vid), "shipped", "z"))
            self.assertFalse(Path(str(vid) + ".meta.json").exists())

    def test_the_ledger_door_is_where_the_stamp_lives(self):
        src = (BASE / "main.py").read_text(encoding="utf-8")
        self.assertIn('stamp_ship_sidecar(file, "shipped", video_id)', src,
                      "queue, crew, app and direct ships all pass _record_upload")


class BurstCapKnobTests(SandboxCase):
    """The number the cap's own comment promised the owner. Measured 2026-12-16.

    Six ships in a rolling day is a sane guard against a channel that posts like
    a bot. A guard the owner cannot raise without editing the spine is not a
    guard, it is a surprise: the comment said "Owner raises the number, never the
    code" while the number sat typed twice as a literal 6, and at 22:40 it
    grounded a finished, gate-green Short with no dial anywhere to turn.
    """

    def _cap(self, env_value=None, dotenv_value=None):
        ns = {"BASE_DIR": BASE, "os": types.SimpleNamespace(
            getenv=lambda key, default="": (
                env_value if env_value is not None else os.environ.get(key, default)))}
        compile_constants(["BURST_CAP_DEFAULT"], ns)
        fake = types.ModuleType("dotenv")
        fake.dotenv_values = lambda path: {"JOJO_BURST_CAP": dotenv_value or ""}
        with patch.dict(sys.modules, {"dotenv": fake}):
            compile_functions(["burst_cap"], ns)
            return ns["burst_cap"]()

    def test_the_owner_number_reaches_the_ship_path(self):
        self.assertEqual(self._cap(env_value="3"), 3)
        self.assertEqual(self._cap(dotenv_value="9"), 9)

    def test_a_number_outside_any_sane_range_is_clamped_not_obeyed(self):
        self.assertEqual(self._cap(env_value="999"), 24)
        self.assertEqual(self._cap(env_value="0"), 1,
                         "a cap of zero would ground every ship forever")

    def test_junk_and_silence_keep_the_default(self):
        self.assertEqual(self._cap(env_value="banana"), 6)
        self.assertEqual(self._cap(env_value="", dotenv_value=""), 6)

    def test_the_cap_no_longer_lives_in_a_literal(self):
        src = (BASE / "main.py").read_text(encoding="utf-8")
        self.assertNotIn("_n24 >= 6", src)
        self.assertNotIn("_n24BC >= 6", src)
        self.assertEqual(src.count(">= burst_cap()"), 3,
                         "the sweep door, every row inside the fire loop, and the "
                         "direct ship path all read one number; measured 2026-12-17: "
                         "counted once per sweep, six queued rows spent six slots and "
                         "the channel reached 12 ships against a limit of 6")


class ReelsLegSaysWhyTests(SandboxCase):
    """Standing order, 2026-12-17: "we go for both always for maximum reach".

    A ship is not finished until the file has an answer from Instagram as well
    as YouTube -- so the leg has to return that answer in all circumstances,
    including the ones where Meta refused, the token died, or the file never got
    a public url. A leg that raises takes the YouTube shipment down with it and
    the machine reports a failure that did not happen; a leg that returns ""
    reports a half-ship as a ship.
    """

    def _leg(self, auto_post):
        mod = types.ModuleType("reels_engine")
        mod.auto_post = auto_post
        ns = {}
        with patch.dict(sys.modules, {"reels_engine": mod}):
            compile_functions(["_reel_leg", "_reel_leg_block",
                               "_ship_queue_read", "_voice_engine", "_voice_tongue", "_voice_door"], ns)
            with contextlib.redirect_stdout(io.StringIO()):
                return ns["_reel_leg"]("whatever_final.mp4")

    def test_refusal_is_words_not_a_raise(self):
        out = self._leg(lambda *a, **k: (_ for _ in ()).throw(
            RuntimeError("no public url: Dropbox mirror refused the file")))
        self.assertTrue(out.startswith("failed:"), out)
        self.assertIn("public url", out, out)

    def test_a_queue_note_reaches_the_ship_row(self):
        self.assertEqual(self._leg(
            lambda *a, **k: "queued: token expired"), "queued: token expired")

    def test_planted_an_empty_answer_is_not_reported_as_posted(self):
        # The leg returns the owner's words verbatim; if the owner says nothing,
        # the ship row says nothing, and the audit can tell that from a post.
        self.assertEqual(self._leg(lambda *a, **k: ""), "")


class VoiceDoorTests(unittest.TestCase):
    """The script door that parked every shift on 2026-12-18, tested at last.

    Measured on the owner box: app_settings.json carried the menu label
    "English Male - Brian (internet)" while the director stamped the storyboard
    with the engine id "kokoro-heart". The door compared those two strings with
    != and aborted, so pressing Start could never produce anything -- and no test
    covered the comparison, which is why a healthy machine parked forever.
    """

    def setUp(self):
        self.ns = {}
        compile_functions(["_voice_engine", "_voice_tongue", "_voice_door"],
                          self.ns)

    def test_a_menu_label_and_an_engine_id_are_the_same_voice(self):
        self.assertNotEqual("English Male - Brian (internet)", "kokoro-heart")
        self.assertEqual(self.ns["_voice_engine"](
            "English Male - Brian (internet)"), "en-US-BrianMultilingualNeural")
        self.assertEqual(self.ns["_voice_engine"]("kokoro-heart"), "kokoro-heart")
        self.assertEqual(self.ns["_voice_door"](
            {"voice": "kokoro-heart", "language": "en"},
            "English Male - Brian (internet)"), "")

    def test_a_different_tongue_is_still_refused(self):
        why = self.ns["_voice_door"](
            {"voice": "kokoro-heart", "language": "en"},
            "Arabic Female - Salma (Egyptian, free)")
        self.assertIn("EVIDENCE REQUIRED", why)
        self.assertIn("en", why)
        self.assertIn("ar", why)

    def test_the_storyboards_own_language_outranks_the_voice_guess(self):
        plan = {"voice": "kokoro-heart", "language": "ar"}
        self.assertNotEqual(self.ns["_voice_tongue"]("kokoro-heart"), "ar")
        self.assertIn("EVIDENCE REQUIRED", self.ns["_voice_door"](
            plan, "English Female - Heart (offline)"))
        self.assertEqual(self.ns["_voice_door"](
            plan, "Arabic Female - Salma (Egyptian, free)"), "")

    def test_an_unknown_voice_never_crashes_the_door(self):
        self.assertEqual(self.ns["_voice_engine"](""), "")
        self.assertEqual(self.ns["_voice_tongue"]("no-such-voice-anywhere"), "en")
        self.assertEqual(self.ns["_voice_door"](
            {"voice": "kokoro-heart", "language": "en"}, ""), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
