"""Offline integrity and orchestration tests; no real claims, inference or media execution."""
import ast
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
os.environ["JOJO_TEST"] = "1"
sys.dont_write_bytecode = True
SANDBOX = tempfile.TemporaryDirectory(prefix="jojo_storyboard_tests_")
ROOT = Path(SANDBOX.name)
os.environ["JOJO_STATE_DIR"] = str(ROOT)


def deny_external(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "subprocess.Popen", "os.system"}:
        raise AssertionError(f"External operation forbidden: {event}")
    mutations = {"os.mkdir": (0,), "os.remove": (0,), "os.rmdir": (0,),
                 "os.rename": (0, 1), "os.link": (0, 1), "os.symlink": (1,)}
    if event in mutations:
        for index in mutations[event]:
            if not Path(os.fsdecode(args[index])).resolve().is_relative_to(ROOT):
                raise AssertionError(f"Mutation outside sandbox: {event}")
    if event == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
        path = Path(os.fsdecode(args[0])).resolve()
        if path.name in {".env", "token.json", "client_secrets.json", "app_settings.json"}:
            raise AssertionError(f"Owner configuration forbidden: {path.name}")
        flags = args[2] or 0
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC):
            if not path.is_relative_to(ROOT):
                raise AssertionError(f"Write outside sandbox: {path}")


sys.addaudithook(deny_external)
import research_engine as research
import quality_gate
import qa_engine


def run_immediate(coroutine):
    try:
        try:
            coroutine.send(None)
        except StopIteration as result:
            return result.value
        raise AssertionError("Test unexpectedly reached asynchronous external work")
    finally:
        coroutine.close()


def functions_from(name, wanted, namespace=None, real_globals=False):
    """Exec the named top-level functions of `name` in a controlled namespace.

    `real_globals` seeds the imported module's own globals first, so module
    constants a function grows to read (to_ascii, _GAPS, RACE_WAIT_SEC) exist
    without the test re-declaring them one NameError at a time. The caller's
    namespace is applied last, so every mock still wins over the real thing.
    """
    tree = ast.parse((BASE / name).read_text(encoding="utf-8"))
    nodes = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
             and node.name in wanted]
    if {node.name for node in nodes} != set(wanted):
        raise AssertionError(f"Missing production functions: {wanted}")
    ns = {}
    if real_globals:
        ns.update(vars(__import__(name[:-3])))
    ns.update({"os": os, "json": json, "BRAND_HANDLE": "test", "WIDTH": 1080,
               "HEIGHT": 1920, "List": list, "Dict": dict})
    ns.update(namespace or {})
    exec(compile(ast.Module(body=nodes, type_ignores=[]), name, "exec"), ns)
    return ns


class StoryboardTests(unittest.TestCase):
    def setUp(self):
        self.folder = ROOT / self.id().rsplit(".", 1)[-1]
        self.folder.mkdir()
        self.base_patch = patch.object(research, "BASE", self.folder)
        self.base_patch.start()
        self.addCleanup(self.base_patch.stop)
        self.cache_patch = patch.object(research, "CACHE_DIR", self.folder / "facts")
        self.cache_patch.start()
        self.addCleanup(self.cache_patch.stop)
        self.asset = self.folder / "synthetic-not-a-video.mp4"
        self.asset.write_bytes(b"synthetic fixture, never decoded")
        self.plan = {
            "schema": 1, "topic": "Fixture editor", "niche": "Tech", "voice": "test-en",
            "language": "en", "metadata": {"title": "Fixture editor save action", "description": "Fixture only", "tags": []},
            "sources": [{"id": "manual", "url": "https://example.invalid/manual",
                         "text": "Click Save to store the current document."}],
            "lines": [{"section": "step", "text": "Click Save to store the current document.",
                       "claim_type": "factual", "support": [{"source_id": "manual", "quote": "Click Save to store the current document."}],
                       "support_note": "Synthetic reviewer says this excerpt supports the whole line.",
                       "demonstration_required": {"starting_state": "Fixture editor with unsaved document",
                                                  "action": "Click Save", "observable_result": "Document shows saved state"},
                       "demonstration": {"path": str(self.asset), "sha256": hashlib.sha256(self.asset.read_bytes()).hexdigest(),
                                         "start": 2.0, "end": 6.0, "min_rate": 0.8, "max_rate": 1.25,
                                         "shows": "Synthetic save action and saved result", "caption_safe": True,
                                         "observed": {"starting_state": {"at": 2.0, "description": "Unsaved document"},
                                                      "action": {"at": 3.0, "description": "Save click"},
                                                      "observable_result": {"at": 5.0, "description": "Saved state visible"}},
                                         # 0.6s mirrors production RESULT_READ_SEC. The
                                         # fixture used 1.0s against an interval that
                                         # only leaves (6.0-5.0)/1.25 = 0.8s at the
                                         # fastest rate it signs, which is the exact
                                         # shape that parked the live render -- the door
                                         # now refuses it, so the fixture has to be legal.
                                         "min_result_seconds": 0.6}}],
        }
        self.expiry = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
        self.save()
        self.video = functions_from("video_engine.py", {"validate_demonstrations", "demonstration_plan", "demonstration_command", "probe_duration", "cut_match_row", "create_video"})

    def save(self):
        path = research.storyboard_path(self.plan["topic"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.plan), encoding="utf-8")

    def approve(self):
        self.save()
        research.approve_storyboard(self.plan["topic"], "synthetic-test-reviewer", research.storyboard_digest(self.plan), self.expiry)
        return research.storyboard_script(self.plan)

    def test_integrity_alone_does_not_approve(self):
        research.validate_storyboard(self.plan)
        with self.assertRaisesRegex(RuntimeError, "EVIDENCE REQUIRED"):
            research.load_storyboard(self.plan["topic"])

    def test_reviewed_fixture_survives_exact_round_trip(self):
        script = self.approve()
        plan, receipt = research.require_storyboard(script, self.plan["topic"], self.plan["metadata"]["title"], "test-en", self.plan["metadata"])
        self.assertEqual(plan, self.plan)
        self.assertEqual(receipt["basis"], "human-attestation")
        self.assertTrue(quality_gate.evidence_check(script, plan["topic"], plan["metadata"]["title"])["ok"])

    def test_fabricated_source_quote_is_rejected(self):
        self.plan["lines"][0]["support"][0]["quote"] = "The API token has 32 characters."
        with self.assertRaisesRegex(ValueError, "quote is absent"):
            research.validate_storyboard(self.plan)

    def test_unsupported_line_is_rejected(self):
        self.plan["lines"][0]["support"] = []
        with self.assertRaisesRegex(ValueError, "no supporting"):
            research.validate_storyboard(self.plan)

    def test_editorial_exemption_still_needs_explicit_review(self):
        self.plan["lines"][0].update(claim_type="editorial", support=[], support_note="Fixture-only CTA, no factual assertion")
        research.validate_storyboard(self.plan)
        with self.assertRaises(RuntimeError):
            research.load_storyboard(self.plan["topic"])

    def test_changed_asset_invalidates_review(self):
        script = self.approve()
        self.asset.write_bytes(b"different fixture")
        with self.assertRaisesRegex(RuntimeError, "bytes changed"):
            research.require_storyboard(script)

    def test_missing_asset_invalidates_review(self):
        script = self.approve()
        self.asset.unlink()
        with self.assertRaisesRegex(RuntimeError, "existing local MP4"):
            research.require_storyboard(script)

    def test_remote_asset_is_not_downloaded(self):
        self.plan["lines"][0]["demonstration"]["path"] = "https://example.invalid/video.mp4"
        with self.assertRaisesRegex(ValueError, "existing local MP4"):
            research.validate_storyboard(self.plan)

    def test_edited_source_or_title_invalidates_review(self):
        script = self.approve()
        for key in ("title", "description"):
            original = self.plan["metadata"][key]
            self.plan["metadata"][key] += " changed"
            self.save()
            with self.assertRaisesRegex(RuntimeError, "changed after review"):
                research.require_storyboard(script)
            self.plan["metadata"][key] = original
        self.plan["sources"][0]["text"] += " Changed context."
        self.save()
        with self.assertRaisesRegex(RuntimeError, "changed after review"):
            research.require_storyboard(script)

    def test_hook_translation_and_demonstration_changes_invalidate_review(self):
        script = self.approve()
        for key, value in (("text", "Different hook with $0"), ("text", "نص جديد"), ("section", "hook"), ("demonstration", {})):
            changed = copy.deepcopy(script)
            changed[0][key] = value
            with self.assertRaisesRegex(RuntimeError, "changed after review"):
                research.require_storyboard(changed)

    def test_wrong_topic_voice_metadata_and_title_are_rejected(self):
        script = self.approve()
        for kwargs in ({"topic": "Other topic"}, {"voice": "ar-EG-SalmaNeural"}, {"title": "Other title"}, {"metadata": {}}):
            with self.assertRaises(RuntimeError):
                research.require_storyboard(script, **kwargs)

    def test_the_gate_accepts_every_shape_of_the_reviewed_choice(self):
        """The park that stopped every shift on 2026-12-18, fixed at the gate.

        ``stage_script`` tolerates the reviewed engine being swapped for another
        voice in the same tongue; the gate six lines later compared raw strings,
        and the two sides of that choice are not the same string: the director
        stamps an engine id ("kokoro-heart"), app_settings.json holds the menu
        label ("English Male - Brian (internet)"), and a run that already
        resolved it carries the voice name ("en-US-BrianMultilingualNeural").
        PLANTED: with the old ``voice != plan["voice"]``, the first of these
        three raised "voice differs from the reviewed edition" and the run died
        at voiceover after 25 minutes of work -- 14 parked shifts, nothing wrong
        but the comparison.
        """
        script = self.approve()
        _title = self.plan["metadata"]["title"]
        _meta = self.plan["metadata"]
        for _shape in ("kokoro-heart", "kokoro-michael", "English Female - Heart (offline)",
                       "English Male - Brian (internet)", "en-US-BrianMultilingualNeural",
                       "en-US-AvaMultilingualNeural", "gemini-en", ""):
            self.assertEqual(research.voice_conflict(self.plan, _shape), "",
                             "the gate refused %r, a voice in the reviewed tongue" % (_shape,))
            research.require_storyboard(script, self.plan["topic"], _title, _shape, _meta)
        # A different tongue is a different script and stays refused, both ways.
        self.assertIn("EVIDENCE REQUIRED",
                      research.voice_conflict(self.plan, "ar-EG-SalmaNeural"))
        self.assertIn("EVIDENCE REQUIRED",
                      research.voice_conflict(self.plan, "Arabic Female - Salma (Egyptian, free)"))
        with self.assertRaisesRegex(RuntimeError, "speaks en, this run speaks ar"):
            research.require_storyboard(script, self.plan["topic"], _title,
                                       "Arabic Female - Salma (Egyptian, free)", _meta)
        _ar_plan = dict(self.plan, voice="kokoro-heart", language="ar")
        self.assertEqual(research.voice_conflict(_ar_plan, "Arabic Female - Salma (Egyptian, free)"), "")
        self.assertIn("EVIDENCE REQUIRED", research.voice_conflict(_ar_plan, "kokoro-heart"))

    def test_expired_review_is_rejected(self):
        script = self.approve()
        path = research.storyboard_path(self.plan["topic"]).with_suffix(".review.json")
        receipt = json.loads(path.read_text())
        receipt["valid_until"] = "2000-01-01T00:00:00+00:00"
        path.write_text(json.dumps(receipt))
        with self.assertRaisesRegex(RuntimeError, "expired"):
            research.require_storyboard(script)

    def test_reviewer_must_attest_to_current_digest(self):
        with self.assertRaisesRegex(ValueError, "changed since"):
            research.approve_storyboard(self.plan["topic"], "fixture", "0" * 64, self.expiry)

    def test_nonfinite_or_reversed_interval_is_rejected(self):
        for key, val in (("end", float("inf")), ("start", -1), ("end", 1), ("min_rate", 0)):
            changed = copy.deepcopy(self.plan)
            changed["lines"][0]["demonstration"][key] = val
            with self.assertRaises(ValueError):
                research.validate_storyboard(changed)

    def test_draft_never_overwrites_in_progress_review(self):
        path = research.storyboard_path(self.plan["topic"])
        before = path.read_bytes()
        with self.assertRaises(FileExistsError):
            research.write_storyboard_draft(self.plan["topic"], "Tech", "test-en", "en", [], {}, {})
        self.assertEqual(before, path.read_bytes())

    def test_production_uses_reviewed_words_not_template_hook(self):
        self.approve()
        ns = functions_from("main.py", {"stage_script", "_voice_door", "_voice_engine", "_voice_tongue"}, {"LAST_PROVENANCE": {}, "LAST_HOOK_LAB": {"winner": "Unverified $0 template"}})
        result = run_immediate(ns["stage_script"]("Tech", self.plan["topic"], "test-en", "", [], [], Mock(), Mock(), Mock()))
        self.assertEqual(result[0][0]["text"], self.plan["lines"][0]["text"])
        self.assertEqual(result[1], self.plan["metadata"])
        self.assertEqual(ns["LAST_HOOK_LAB"]["winner"], "")

    def test_pending_storyboard_stops_before_drafting_or_voice(self):
        ns = functions_from("main.py", {"stage_script", "_voice_door", "_voice_engine", "_voice_tongue"})
        with self.assertRaisesRegex(RuntimeError, "EVIDENCE REQUIRED"):
            run_immediate(ns["stage_script"]("Tech", self.plan["topic"], "test-en", "", [], [], Mock(), Mock(), Mock()))

    def test_sourcing_uses_local_binding_without_network(self):
        script = self.approve()
        ns = functions_from("main.py", {"stage_clips"})
        scenes, sourcer = run_immediate(ns["stage_clips"]("Tech", self.plan["topic"], "test-en", script, self.plan["metadata"]["title"], 3, Mock(side_effect=AssertionError("UI not allowed")), True, None, False, 0, Mock(), Mock(), Mock()))
        self.assertEqual(scenes, {script[0]["text"]: [str(self.asset)]})
        self.assertIsNone(sourcer)

    def test_voice_refuses_unreviewed_script_before_synthesis(self):
        ns = functions_from("main.py", {"stage_voice"})
        tts = types.SimpleNamespace(VOICE_LANG={"test-en": "en"}, VOICE_PROFILES={"finance": {"primary": "test-en"}})
        with patch.dict(sys.modules, {"tts_engine": tts}):
            with self.assertRaisesRegex(RuntimeError, "EVIDENCE REQUIRED"):
                run_immediate(ns["stage_voice"]("Tech", self.plan["topic"], "test-en", [{"text": "Invented"}], "Title", "id", Mock(), Mock(), Mock()))

    def test_whole_reviewed_interval_survives_planning(self):
        script = self.approve()
        cuts, plan = self.video["demonstration_plan"](script, [4.0], lambda _: 12.0)
        self.assertEqual(cuts[0][1:4], (2.0, 4.0, "demonstration"))
        self.assertEqual(plan[0]["source_end"], 6)
        self.assertEqual(plan[0]["playback_rate"], 1)
        self.assertIsNone(plan[0]["match"])
        self.assertEqual(plan[0]["source_sha256"], script[0]["demonstration"]["sha256"])

    def test_playback_limits_prevent_truncating_outcome(self):
        script = self.approve()
        for duration in (1.0, 12.0):
            with self.assertRaisesRegex(RuntimeError, "outside its reviewed range"):
                self.video["demonstration_plan"](script, [duration], lambda _: 12.0)

    def test_interval_beyond_media_is_rejected(self):
        script = self.approve()
        with self.assertRaisesRegex(RuntimeError, "exceeds readable media"):
            self.video["demonstration_plan"](script, [4.0], lambda _: 3.0)

    def test_demonstration_needs_observations_not_just_a_shot_request(self):
        for key, value in (("observed", {}), ("min_result_seconds", None)):
            changed = copy.deepcopy(self.plan)
            changed["lines"][0]["demonstration"][key] = value
            with self.assertRaises(ValueError):
                research.validate_storyboard(changed)
        self.plan["lines"][0]["demonstration"]["observed"]["observable_result"]["at"] = 6
        with self.assertRaisesRegex(ValueError, "inside the reviewed interval"):
            research.validate_storyboard(self.plan)

    def test_retiming_preserves_result_reading_time_and_event_positions(self):
        script = self.approve()
        _, plan = self.video["demonstration_plan"](script, [4.0], lambda _: 12.0)
        self.assertEqual(plan[0]["observed_events"]["action"]["output_time"], 1)
        self.assertEqual(plan[0]["observed_events"]["observable_result"]["output_time"], 3)
        self.assertEqual(plan[0]["result_visible_seconds"], 1)

    def test_the_door_and_the_renderer_agree_on_reading_time(self):
        """An approved storyboard cannot park the render; an unapproved one can.

        validate_storyboard used to wave through an interval that held its
        result for 0.279s at the fastest playback the very same plan authorised
        against a 0.6s floor, and the live run died in stage_voice with
        "result would be visible for only 0.546s" (measured 2026-12-15). The
        door now applies the renderer's own inequality at its worst legal rate, so
        reaching the render-side refusal takes skipping the door -- which is what
        the second half of this test plants.
        """
        script = self.approve()
        for duration in (3.4, 4.0, 5.0):
            self.video["demonstration_plan"](script, [duration], lambda _: 12.0)
        tight = copy.deepcopy(self.plan)
        tight["lines"][0]["demonstration"]["min_result_seconds"] = 0.9
        with self.assertRaisesRegex(ValueError, "would park the render"):
            research.validate_storyboard(tight)
        bypass = copy.deepcopy(script)
        bypass[0]["demonstration"]["min_result_seconds"] = 0.9
        with self.assertRaisesRegex(RuntimeError, "reviewed reading time"):
            self.video["demonstration_plan"](bypass, [3.4], lambda _: 12.0)

    def test_metadata_cannot_substitute_an_unrelated_topic_pool(self):
        line, snapshot = self.proposed_line()
        metadata = research.draft_metadata([line], snapshot)
        self.assertEqual(metadata["title"], line["text"])
        self.assertIn(line["text"], metadata["description"])
        self.assertIn(snapshot["facts"][0]["url"], metadata["description"])
        self.assertEqual(metadata["tags"], [])
        self.assertEqual(research.draft_metadata([line], snapshot, "Explicit review title")["title"], "Explicit review title")

    def test_command_contains_no_random_crop_or_loop(self):
        command = self.video["demonstration_command"](str(self.asset), 2, 4, 4, "not-executed.mp4")
        self.assertNotIn("-stream_loop", command)
        filters = command[command.index("-vf") + 1]
        self.assertIn("force_original_aspect_ratio=decrease", filters)
        self.assertNotIn("crop", filters)
        self.assertNotIn("zoompan", filters)
        self.assertEqual(command[command.index("-ss") + 1], "2.000000")

    def test_direct_renderer_refuses_unreviewed_or_swapped_assets(self):
        render = self.video["create_video"]
        with self.assertRaisesRegex(RuntimeError, "EVIDENCE REQUIRED"):
            render("absent.mp3", str(self.folder), "absent.mp4", [{"text": "Unsupported"}])
        script = self.approve()
        with self.assertRaisesRegex(RuntimeError, "scene assets differ"):
            render("absent.mp3", str(self.folder), "absent.mp4", script, scene_videos={script[0]["text"]: ["wrong.mp4"]})
        with self.assertRaisesRegex(RuntimeError, "Measured per-line"):
            render("absent.mp3", str(self.folder), "absent.mp4", script)

    def test_semantic_score_is_never_invented(self):
        row = self.video["cut_match_row"]([], 0, "placeholder.mp4")
        self.assertEqual(row["clip_score"], "not-measured")

    def test_technical_abstention_is_not_clean(self):
        def unavailable(path, dur, line_text=""):
            qa_engine._probe_dark("qa.fixture", "no instrument")
            return []
        with patch.object(qa_engine, "check_cut", side_effect=unavailable):
            result = qa_engine.inspect_cut("not-opened", 4)
        self.assertFalse(result["issues"])
        self.assertEqual(result["unmeasured"][0]["probe"], "qa.fixture")
        self.assertIsNone(qa_engine._CUT_UNMEASURED.get())

    def test_technical_failure_is_not_clean(self):
        with patch.object(qa_engine, "check_cut", return_value=["black-frames"]):
            result = qa_engine.inspect_cut("not-opened", 4)
        self.assertEqual(result, {"issues": ["black-frames"], "unmeasured": []})

    def test_failed_ffmpeg_probe_is_recorded_as_unmeasured(self):
        with patch.object(qa_engine, "_run", return_value=types.SimpleNamespace(returncode=1, stderr="decode failed")), patch.object(qa_engine, "_frames_frozen", return_value=False), patch.object(qa_engine, "_frames_dark", return_value=False):
            result = qa_engine.inspect_cut("not-opened", 4)
        self.assertTrue(result["unmeasured"])

    def test_saved_bad_video_cannot_reuse_its_green_gate(self):
        """A script saved before the storyboard road has no evidence to review,
        so today's gate must refuse it even though it shipped green then.

        This used to read one hard-coded file out of `output/`
        (Magical_AI_tool_..._20261125_121116_cuts.json) and would crash with
        FileNotFoundError the moment that render was rotated away -- which is
        what happened, and which would happen on every buyer machine too,
        because `output/` is not a synced directory. So the shape is planted
        here from the keys a real pre-road cuts file carries (t, dur, src,
        line, text, motion -- no `_storyboard`, no `support`), and any real
        survivor still on disk is checked against the same refusal.
        """
        _pre_road = {"cuts": [
            {"t": 0.0, "dur": 2.4, "src": "stock/a.mp4", "line": 0,
             "text": "Why are discarded plastic bags turning into sneakers?",
             "motion": 3},
            {"t": 2.4, "dur": 3.1, "src": "stock/b.mp4", "line": 1,
             "text": "The founder licensed a membrane made from bottle caps.",
             "motion": 5},
        ]}
        scripts = [{"text": cut["text"], "section": "step"}
                   for cut in _pre_road["cuts"]]
        result = quality_gate.evidence_check(scripts, "Plastic bags into sneakers")
        self.assertFalse(result["ok"], result["detail"])
        self.assertIn("EVIDENCE REQUIRED", result["detail"])

        survivors = []
        for _p in sorted((BASE / "output").glob("*_cuts.json")):
            try:
                _d = json.loads(_p.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            _cs = _d.get("cuts") if isinstance(_d, dict) else None
            if _cs and all(("text" in c) for c in _cs if isinstance(c, dict)):
                survivors.append((_p, _cs))
        for _p, _cs in survivors:
            _old = [{"text": c["text"], "section": "step"} for c in _cs]
            _r = quality_gate.evidence_check(_old, _p.stem.split("_20")[0])
            self.assertFalse(
                _r["ok"],
                f"{_p.name}: a saved cut with no reviewed storyboard passed "
                f"the evidence gate: {_r['detail']}")
            self.assertIn("EVIDENCE REQUIRED", _r["detail"])

    def test_malformed_evidence_fails_with_a_clear_refusal(self):
        for value in (None, [], [None], ["text"], [{"_storyboard": {}}]):
            with self.assertRaisesRegex(RuntimeError, "EVIDENCE REQUIRED"):
                research.require_storyboard(value)
        self.approve()
        path = research.storyboard_path(self.plan["topic"])
        for value in (None, [], "not an object"):
            path.write_text(json.dumps(value))
            with self.assertRaisesRegex(RuntimeError, "EVIDENCE REQUIRED"):
                research.load_storyboard(self.plan["topic"])

    def test_media_probe_never_invents_eight_seconds(self):
        for result in (types.SimpleNamespace(returncode=1, stdout="", stderr="bad"),
                       types.SimpleNamespace(returncode=0, stdout='{"streams": [], "format": {"duration": "12"}}'),
                       types.SimpleNamespace(returncode=0, stdout='{"streams": [{"codec_type": "video"}], "format": {"duration": "NaN"}}')):
            self.video["_run"] = Mock(return_value=result)
            with self.assertRaisesRegex(RuntimeError, "Cannot measure demonstration"):
                self.video["probe_duration"](str(self.asset))
        self.video["_run"] = Mock(return_value=types.SimpleNamespace(returncode=0, stdout='{"streams": [{"codec_type": "video"}], "format": {"duration": "12"}}'))
        self.assertEqual(self.video["probe_duration"](str(self.asset)), 12)

    def test_voice_checks_media_and_language_before_synthesis(self):
        script = self.approve()
        synth = Mock(side_effect=AssertionError("Synthesis must not start"))
        ns = functions_from("main.py", {"stage_voice"}, {"generate_audio_with_background": synth})
        tts = types.SimpleNamespace(VOICE_LANG={"test-en": "en"}, VOICE_PROFILES={"finance": {"primary": "test-en"}})
        media = types.SimpleNamespace(validate_demonstrations=Mock(side_effect=RuntimeError("Unreadable media")))
        with patch.dict(sys.modules, {"tts_engine": tts, "video_engine": media}):
            with self.assertRaisesRegex(RuntimeError, "Unreadable media"):
                run_immediate(ns["stage_voice"]("Tech", self.plan["topic"], "test-en", script, self.plan["metadata"]["title"], "fixture", Mock(), Mock(), Mock()))
            self.plan["language"] = "ar"
            script = self.approve()
            with self.assertRaisesRegex(RuntimeError, "translate and review"):
                run_immediate(ns["stage_voice"]("Tech", self.plan["topic"], "test-en", script, self.plan["metadata"]["title"], "fixture", Mock(), Mock(), Mock()))
        synth.assert_not_called()
        self.assertEqual(media.validate_demonstrations.call_count, 1)

    def test_voice_uses_only_exact_measured_timings(self):
        self.plan["lines"][0]["demonstration"]["end"] = 8
        script = self.approve()
        row = {"text": script[0]["text"], "section": "step", "duration": 6.0}
        timing = {"lines": [row]}
        async def synth(**kwargs):
            Path(kwargs["output_path"]).write_bytes(b"not audio; never decoded")
            if timing is not None:
                Path(kwargs["output_path"] + ".timings.json").write_text(json.dumps(timing), encoding="utf-8")
        tts = types.SimpleNamespace(VOICE_LANG={"test-en": "en"}, VOICE_PROFILES={"finance": {"primary": "test-en"}}, audit_vo_with_whisper=Mock(return_value={}))
        self.video["probe_duration"] = lambda path: 12
        media = types.SimpleNamespace(validate_demonstrations=self.video["validate_demonstrations"], demonstration_plan=self.video["demonstration_plan"])
        ns = functions_from("main.py", {"stage_voice"}, {"AUDIO_DIR": self.folder, "generate_audio_with_background": synth, "_probe_duration": lambda path: 6})
        with patch.dict(sys.modules, {"tts_engine": tts, "video_engine": media}):
            result = run_immediate(ns["stage_voice"]("Tech", self.plan["topic"], "test-en", script, self.plan["metadata"]["title"], "good", Mock(), Mock(), Mock()))
            self.assertEqual(result[1], [6.0])
            bad_timings = (None, {"lines": []}, {"lines": [dict(row, text="Different narration")]},
                           {"lines": [dict(row, duration=5)]}, {"lines": [dict(row, duration=float("nan"))]})
            for i, timing in enumerate(bad_timings):
                with self.assertRaisesRegex(RuntimeError, "Measured voice timings required"):
                    run_immediate(ns["stage_voice"]("Tech", self.plan["topic"], "test-en", script, self.plan["metadata"]["title"], f"bad{i}", Mock(), Mock(), Mock()))

    def renderer_stubs(self):
        run = Mock(return_value=types.SimpleNamespace(returncode=0, stderr="", stdout="1080,1920"))
        self.video.update(_run=run, SPAWN_CRASH=-999,
                          probe_duration=lambda path: 12,
                          AudioFileClip=lambda path: types.SimpleNamespace(duration=4, close=Mock()),
                          build_arabic_caption_plan=Mock(return_value=[]), render_captions_ass=Mock(),
                          _ass_filter_path=lambda path: path, audit_captions=Mock(return_value=[True]),
                          spotcheck_artifact=Mock(), shutil=types.SimpleNamespace(rmtree=Mock()))
        # The subject gap is a real CLIP question; a render fixture has no
        # footage to judge, so it abstains unless a test plants a number.
        import visual_matcher as _VM
        _real_gap = getattr(_VM, "self_report_gap", None)
        _VM.self_report_gap = lambda *a, **k: None
        if _real_gap is not None:
            self.addCleanup(setattr, _VM, "self_report_gap", _real_gap)
        return run

    def test_renderer_orchestration_preserves_interval_and_provenance(self):
        script = self.approve()
        run = self.renderer_stubs()
        output = str(self.folder / "not-rendered.mp4")
        with patch.object(qa_engine, "inspect_cut", return_value={"issues": [], "unmeasured": []}), patch.object(qa_engine, "cross_match", return_value=([True], [0.0])):
            result = self.video["create_video"]("not-opened.mp3", str(self.folder), output, script, line_durations=[4.0])
        self.assertEqual(result, output)
        commands = [call.args[0] for call in run.call_args_list]
        self.assertEqual(sum(c[0] == "ffmpeg" for c in commands), 2)
        self.assertEqual(commands[0][commands[0].index("-ss") + 1], "2.000000")
        self.assertEqual(commands[0][commands[0].index("-i") + 1], str(self.asset))
        self.assertFalse(Path(output).exists())
        sidecar = json.loads(Path(output).with_suffix("").with_name("not-rendered_cuts.json").read_text())
        self.assertEqual(sidecar["storyboard"], self.plan)
        self.assertEqual(sidecar["cuts"][0]["source_end"], 6)
        self.assertEqual(sidecar["match"][0]["clip_score"], "not-measured")

    def test_renderer_refuses_failed_or_unknown_take_before_concat(self):
        script = self.approve()
        for i, audit in enumerate(({"issues": ["black-frames"], "unmeasured": []},
                                    {"issues": [], "unmeasured": [{"probe": "fixture"}]})):
            run = self.renderer_stubs()
            # The dark take spends its two allowed exposure repairs and is still
            # refused; an unmeasured take spends none, because a grade cannot
            # invent the measurement that is missing.
            shots = [audit] * 3 if i == 0 else [audit]
            with patch.object(qa_engine, "inspect_cut", side_effect=shots):
                with self.assertRaisesRegex(RuntimeError, "technical QA refused") as _cm:
                    self.video["create_video"]("not-opened.mp3", str(self.folder), str(self.folder / f"blocked{i}.mp4"), script, line_durations=[4.0])
            self.assertEqual(run.call_count, 3 if i == 0 else 1)
            self.assertNotIn("-f", run.call_args.args[0])
            if i:
                self.assertNotIn("eq=", " ".join(run.call_args.args[0]))
            else:
                self.assertIn("did not clear it", str(_cm.exception))

    def test_dark_take_is_regraded_on_the_attested_interval_then_written(self):
        # Measured 2026-12-17, ship attempt 2: cut_000 read 15.7/255 mean luma,
        # qa_engine's own comment promised "the render retries a fresh offset
        # automatically", no such code existed, and the exception killed the whole
        # video at the render stage. The repair is a grade of the same attested
        # interval -- not a different slice of footage.
        script = self.approve()
        run = self.renderer_stubs()
        dark = {"issues": ["too-dark"], "unmeasured": []}
        clean = {"issues": [], "unmeasured": []}
        output = str(self.folder / "graded.mp4")
        with patch.object(qa_engine, "inspect_cut", side_effect=[dark, clean]), patch.object(qa_engine, "cross_match", return_value=([True], [0.0])):
            self.video["create_video"]("not-opened.mp3", str(self.folder), output, script, line_durations=[4.0])
        cut_cmds = [c.args[0] for c in run.call_args_list
                    if c.args[0][0] == "ffmpeg" and "-ss" in c.args[0]]
        self.assertEqual(len(cut_cmds), 2)
        self.assertNotIn("eq=", " ".join(cut_cmds[0]))
        self.assertTrue(any("eq=gamma=" in " ".join(c) for c in cut_cmds[1:]))
        self.assertEqual(cut_cmds[0][cut_cmds[0].index("-ss") + 1],
                         cut_cmds[1][cut_cmds[1].index("-ss") + 1],
                         "a repair may not swap the footage the crew watched")
        sidecar = json.loads((self.folder / "graded_cuts.json").read_text())
        self.assertTrue(sidecar["match"][0].get("exposure_grade"),
                        "a graded take that hides its grade is an unreported edit")

    def test_frozen_or_semantic_take_is_never_rescued_by_a_grade(self):
        # Exposure is the only defect a grade answers. Brightening a frozen frame
        # or a shot that shows the wrong thing manufactures a pass.
        script = self.approve()
        for issue in (["frozen-footage"], ["semantic-mismatch(0.05)"]):
            run = self.renderer_stubs()
            with patch.object(qa_engine, "inspect_cut", return_value={"issues": issue, "unmeasured": []}):
                with self.assertRaisesRegex(RuntimeError, "technical QA refused"):
                    self.video["create_video"]("not-opened.mp3", str(self.folder), str(self.folder / "rescued.mp4"), script, line_durations=[4.0])
            self.assertEqual(run.call_count, 1, f"{issue} was re-graded instead of refused")
            self.assertNotIn("eq=", " ".join(run.call_args.args[0]))

    def test_the_spoken_line_reaches_the_cut_audit(self):
        # check_cut could judge a take against its own sentence for a year and
        # nobody handed it the sentence: 7 of 8 cuts in
        # best_mechanic_seriously_20261217_000624_cuts.json read
        # clip_score "not-measured", score_basis "unjudged". The words have to
        # arrive at the instrument that measures them.
        script = self.approve()
        seen = []

        def _capture(path, dur, line_text=""):
            seen.append(line_text)
            return []

        run = self.renderer_stubs()
        with patch.object(qa_engine, "check_cut", side_effect=_capture), patch.object(qa_engine, "cross_match", return_value=([True], [0.0])):
            self.video["create_video"]("not-opened.mp3", str(self.folder), str(self.folder / "judged.mp4"), script, line_durations=[4.0])
        self.assertEqual(seen, [script[0]["text"]],
                         "the cut was audited without ever being told its line")

    def test_clip_that_pictures_its_own_subject_better_is_refused(self):
        # PLANTED with the real bytes: pouring_olive_oil_10432073.mp4 measured
        # 0.342 on "pouring olive oil" against 0.258 on the line it aired under
        # ("an oil change shouldn't take three hours") -- a frying pan under a
        # sump, which every absolute CLIP floor in the machine passed.
        script = self.approve()
        run = self.renderer_stubs()
        import visual_matcher as _VM
        _VM.self_report_gap = lambda *a, **k: {"own": 0.342, "line": 0.258,
                                               "gap": 0.084,
                                               "subject": "pouring olive oil"}
        with patch.object(qa_engine, "inspect_cut", return_value={"issues": [], "unmeasured": []}), patch.object(qa_engine, "cross_match", return_value=([True], [0.0])):
            with self.assertRaisesRegex(RuntimeError, "belongs to another subject") as _cm:
                self.video["create_video"]("not-opened.mp3", str(self.folder), str(self.folder / "pan.mp4"), script, line_durations=[4.0])
        self.assertIn("pouring olive oil", str(_cm.exception))
        self.assertFalse((self.folder / "pan.mp4").exists(),
                         "the wrong picture was concatenated anyway")

    def test_a_matching_clip_is_written_with_its_number(self):
        script = self.approve()
        run = self.renderer_stubs()
        import visual_matcher as _VM
        _VM.self_report_gap = lambda *a, **k: {"own": 0.239, "line": 0.285,
                                               "gap": -0.046,
                                               "subject": "organising garage shop"}
        with patch.object(qa_engine, "inspect_cut", return_value={"issues": [], "unmeasured": []}), patch.object(qa_engine, "cross_match", return_value=([True], [0.0])):
            self.video["create_video"]("not-opened.mp3", str(self.folder), str(self.folder / "garage.mp4"), script, line_durations=[4.0])
        sidecar = json.loads((self.folder / "garage_cuts.json").read_text())
        self.assertEqual(sidecar["match"][0]["visual_gap"]["gap"], -0.046,
                         "a clip that answers its line is judged and kept")

    def test_an_unanswerable_subject_question_never_vetoes(self):
        # A clip named "3996894" has no subject to ask about. Abstaining is not
        # a pass, and it must not be a fail either -- but it has to be visible.
        script = self.approve()
        run = self.renderer_stubs()
        with patch.object(qa_engine, "inspect_cut", return_value={"issues": [], "unmeasured": []}), patch.object(qa_engine, "cross_match", return_value=([True], [0.0])):
            self.video["create_video"]("not-opened.mp3", str(self.folder), str(self.folder / "abstain.mp4"), script, line_durations=[4.0])
        sidecar = json.loads((self.folder / "abstain_cuts.json").read_text())
        self.assertEqual(sidecar["match"][0]["visual_gap"], "not-measured")

    def test_merge_rejects_changed_metadata_before_any_command(self):
        script = self.approve()
        run = Mock(side_effect=AssertionError("Merge must not start"))
        ns = functions_from("main.py", {"stage_merge"}, {"_run": run})
        with self.assertRaisesRegex(RuntimeError, "metadata changed"):
            run_immediate(ns["stage_merge"]("Tech", self.plan["topic"], "test-en", script, {}, self.plan["metadata"]["title"], "not-opened", "not-opened", False, None, "fixture", Mock(), Mock()))
        run.assert_not_called()

    def test_rendered_evidence_failure_survives_language_merge(self):
        checks = quality_gate.merge_tongue_checks({"evidence": {"ok": True}}, {"evidence": {"ok": False, "detail": "changed narration"}})
        self.assertFalse(checks["evidence"]["ok"])

    def test_full_gate_cannot_trade_evidence_for_a_perfect_score(self):
        with patch.object(quality_gate, "score_video", return_value={"score": 100, "hook": 100}), patch.object(quality_gate, "load_bar", return_value={"floor": 70}):
            result = quality_gate.evaluate([{"text": "Save the current document.", "section": "step"}], [], [], str(self.folder / "absent.mp4"), topic=self.plan["topic"], niche="Tech")
        self.assertEqual(result["score"], 100)
        self.assertEqual(result["verdict"], "FAIL")
        self.assertIn("evidence", result["failed"])

    def test_empty_research_never_invokes_a_writer(self):
        writer = Mock(side_effect=AssertionError("Writer must not run"))
        generator = types.SimpleNamespace(ContentGenerator=Mock())
        brain = types.SimpleNamespace(begin_draft=lambda: "standard", generate_ai_script=writer)
        ns = functions_from("main.py", {"stage_script", "_voice_door", "_voice_engine", "_voice_tongue"}, {"LAST_PROVENANCE": {}, "load_used_lines": lambda: []})
        with patch.dict(sys.modules, {"content_gen": generator, "script_ai": brain}), patch.object(research, "gather", return_value={"facts": []}), patch.object(research, "storyboard_path", return_value=self.folder / "not-present.json"):
            with self.assertRaisesRegex(RuntimeError, "no supporting excerpts"):
                run_immediate(ns["stage_script"]("Tech", self.plan["topic"], "test-en", "", [], [], Mock(), Mock(), Mock()))
        writer.assert_not_called()

    def test_fresh_draft_is_saved_but_never_approved_or_produced(self):
        research.storyboard_path(self.plan["topic"]).unlink()
        snapshot = {"facts": self.plan["sources"]}
        source = research.evidence_sources(snapshot)[0]
        proposed = copy.deepcopy(self.plan["lines"][0])
        proposed["support"][0]["source_id"] = source["id"]
        proposed["keyword"] = "fixture save"
        lines = [research.draft_line(proposed) for _ in range(8)]
        generator = types.SimpleNamespace(generate_metadata=Mock(return_value=copy.deepcopy(self.plan["metadata"])),
                                          generate_script=Mock(side_effect=AssertionError("Template forbidden")),
                                          build_universal=Mock(side_effect=AssertionError("Template forbidden")))
        content = types.SimpleNamespace(ContentGenerator=lambda niche: generator,
                                        action_scores=lambda script: [2] * len(script),
                                        twin_score=lambda script, taken: 0, topic_coverage=lambda script, topic: 8,
                                        chain_score=lambda script: 1, unverified_entities=lambda script: [],
                                        specificity_scores=lambda script: [2] * len(script),
                                        # stage_script stamps a fiction origin
                                        # onto the draft before the review
                                        # attests it. That lane needs a shelf,
                                        # so it is answered here by a stub that
                                        # hands the script back untouched;
                                        # test_fiction_door.py owns the lane and
                                        # asserts this call site.
                                        ensure_fiction_label=lambda script, topic, niche="": script,
                                        # stage_script refuses a draft that reads
                                        # as a vendor's product page. That lane
                                        # needs the research pack, so it is
                                        # answered here by a stub that finds no
                                        # ad in the fixture lines;
                                        # test_ad_copy.py owns the lane and
                                        # asserts this call site.
                                        ad_copy_lines=lambda script: [])
        writer = Mock(return_value=lines)
        brain = types.SimpleNamespace(begin_draft=lambda *args: "standard", generate_ai_script=writer,
                                      available=lambda: True, mark_skeleton=Mock(), mark_cta_goal=Mock(),
                                      cta_goal=lambda: "save", LANG_NAMES={})
        ns = functions_from("main.py", {"stage_script", "_voice_door", "_voice_engine", "_voice_tongue"}, {"LAST_PROVENANCE": {}, "LAST_HOOK_LAB": {},
                            "load_used_lines": lambda: [], "SCRIPT_CANDIDATES": 1,
                            "_draft_teeth": lambda *args: (0, 0, []), "pick_draft": lambda *args: 0,
                            "critic_pass": lambda script, *args, **kwargs: script,
                            # stage_script hands every draft to the title maker
                            # before it is written to disk. That lane needs a
                            # brain, so it is answered here by a stub that hands
                            # the metadata back untouched; test_title_maker.py
                            # owns the lane itself and asserts this call site.
                            "_ship_title_into": lambda meta, *args, **kwargs: (meta, "stub"),
                            # Same reasoning for the repair step the refusal
                            # asks for: it edits a saved draft against the
                            # research, so it belongs to test_review_repair.py.
                            # Answering it with "nothing was fixable" keeps the
                            # invariant this test guards -- the run still aborts.
                            "_scrub_and_note": lambda *args, **kwargs: (0, []),
                            "_note_dark": Mock(side_effect=AssertionError("Unexpected stage error"))})
        with patch.dict(sys.modules, {"content_gen": content, "script_ai": brain,
                                      "tts_engine": types.SimpleNamespace(VOICE_LANG={"test-en": "en"})}), patch.object(research, "gather", return_value={"facts": self.plan["sources"]}), patch.object(research, "park_lessons", return_value=""):
            # 2026-12-15: stage_script no longer stops at "unverified draft
            # saved" and waits for a person. It runs the machine review on its
            # own draft, and that review must refuse this fixture -- it has no
            # bindable local media -- so the run still aborts here. The
            # invariant the name protects is unchanged: saved, never approved,
            # never produced. Only the sentence moved.
            with self.assertRaisesRegex(RuntimeError, "machine review refused"):
                run_immediate(ns["stage_script"]("Tech", self.plan["topic"], "test-ar", self.plan["metadata"]["title"], [], [], Mock(), Mock(), Mock()))
        saved = json.loads(research.storyboard_path(self.plan["topic"]).read_text())
        self.assertFalse(research.storyboard_path(self.plan["topic"]).with_suffix(".review.json").exists(),
                         "a draft that the machine review refused must not carry a receipt")
        self.assertEqual([line["text"] for line in saved["lines"]], [line["text"] for line in lines])
        self.assertEqual(saved["language"], "en")
        self.assertEqual(saved["voice"], "test-ar")
        self.assertEqual(saved["sources"], [source])
        for line in saved["lines"]:
            self.assertEqual(line["support"], proposed["support"])
            self.assertEqual(line["demonstration_required"], proposed["demonstration_required"])
            self.assertFalse(line["demonstration"]["path"])
            self.assertFalse(line["demonstration"]["shows"])
        self.assertFalse(research.storyboard_path(self.plan["topic"]).with_suffix(".review.json").exists())
        self.assertEqual(writer.call_count, 1)
        generator.generate_script.assert_not_called()
        generator.build_universal.assert_not_called()
        generator.generate_metadata.assert_not_called()
        self.assertEqual(saved["metadata"]["title"], self.plan["metadata"]["title"])
        self.assertIn(lines[0]["text"], saved["metadata"]["description"])

    def test_prompts_do_not_reward_fabricated_specificity(self):
        ns = functions_from("script_ai.py", {"_prompt", "_receipt_block",
                                             "_audit_prompt", "_loop_block"},
                            {"draft_skeleton": lambda: ["hook", "method", "proof", "cta"],
                             "cta_goal": lambda: "save", "_live_channel_note": lambda: ""})
        with patch.object(research, "load_cached", return_value={"facts": self.plan["sources"]}):
            receipt = ns["_receipt_block"](self.plan["topic"])
            draft = ns["_prompt"](self.plan["topic"], "Tech", [], [])
            critic = ns["_audit_prompt"](self.plan["lines"], self.plan["topic"], force=[0], weak=[1])
        self.assertIn(self.plan["sources"][0]["url"], receipt)
        self.assertIn("same claim about this subject", critic)
        self.assertNotIn("PUT IN ONE", critic)
        self.assertNotIn("Numbers win", draft)
        self.assertIn("starting state", draft)
        self.assertIn("empty lines list", research.NO_FACTS_BLOCK)
        block = research.as_prompt_block({"facts": self.plan["sources"]})
        self.assertIn("NOT VERIFIED CLAIMS", block)
        self.assertNotIn("SECOND line", block)

    def proposed_line(self):
        snapshot = {"facts": self.plan["sources"]}
        proposed = copy.deepcopy(self.plan["lines"][0])
        proposed["keyword"] = "fixture save"
        proposed["support"][0]["source_id"] = research.evidence_sources(snapshot)[0]["id"]
        return research.draft_line(proposed), snapshot

    def test_source_ids_bind_exact_content_not_list_position(self):
        facts = copy.deepcopy(self.plan["sources"])
        facts.append({"url": "https://example.invalid/other", "text": "Another excerpt."})
        original = research.evidence_sources({"facts": facts})
        reordered = research.evidence_sources({"facts": list(reversed(facts))})
        self.assertEqual(original, list(reversed(reordered)))
        facts[0]["text"] += " Context changed."
        self.assertNotEqual(original[0]["id"], research.evidence_sources({"facts": facts})[0]["id"])
        for source in original:
            self.assertIn(source["id"], research.as_prompt_block({"facts": self.plan["sources"] + [facts[1]]}))

    def test_json_parser_preserves_exact_unicode_quotes(self):
        ns = functions_from("script_ai.py", {"_parse_json"})
        data = {"lines": [{"support": [{"quote": "Use ‘Save’ – only in editor mode; £2,}"}]}]}
        raw = json.dumps(data, ensure_ascii=False)
        self.assertEqual(ns["_parse_json"](raw), data)
        self.assertEqual(ns["_parse_json"]("```json\n" + raw + "\n```"), data)
        with self.assertRaises(ValueError):
            ns["_parse_json"](raw[:-1])

    def test_a_draft_belongs_to_the_words_it_was_written_for(self):
        """PLANTED 2026-12-17, shift 6 attempt 3. `research_engine._slug` hashes
        `subject(topic)` -- the normalised core -- so "World's Most Chill Animal"
        and the yesterday-run "World's Most Chill Animal 😱" both resolved to
        world-s-most-chill-animal-cc09c93f87.json. The review door then refused
        the run ("draft belongs to another topic"), and any door that forgot to
        ask would have produced yesterday's film under today's headline.
        """
        _a = research.storyboard_path("World's Most Chill Animal")
        _b = research.storyboard_path("World's Most Chill Animal \U0001f631")
        self.assertNotEqual(_a, _b, "two headlines cannot share one draft")
        self.assertEqual(_a, research.storyboard_path("World's Most Chill Animal"),
                         "the same headline must find its own draft again")
        self.assertNotEqual(
            research.storyboard_path("Why a Cat Lands on Its Feet"),
            research.storyboard_path("Why a Cat Lands on Its Head"))

    def test_parser_preserves_claim_and_shot_without_truncation(self):
        line, snapshot = self.proposed_line()
        ns = functions_from("script_ai.py", {"_validate"}, {
            "draft_skeleton": lambda: ["step"] * 8}, real_globals=True)
        content = types.SimpleNamespace(reasoning_leak=lambda _: "")
        with patch.dict(sys.modules, {"content_gen": content}):
            parsed = ns["_validate"]({"lines": [copy.deepcopy(line) for _ in range(8)]})
            research.validate_draft_evidence(parsed, snapshot)
            self.assertEqual(parsed[0], line)
            self.assertEqual(parsed[0]["text"], line["text"])
            long_line = copy.deepcopy(line)
            long_line["text"] = "Save the current document " * 7 + "only in editor mode."
            with self.assertRaisesRegex(ValueError, "without losing conditions"):
                ns["_validate"]({"lines": [long_line] * 8})
            self.assertEqual(ns["_validate"]({"lines": [], "missing_evidence": ["Integration is undocumented"]}), [])
            with self.assertRaisesRegex(ValueError, "missing evidence"):
                ns["_validate"]({"lines": []})

    def test_forged_or_changed_source_cannot_bind_a_draft(self):
        """A citation is refused when its BYTES are not on the shelf.

        Measured 2026-12-16, this test asserted one blunt rule: any citation
        naming an unknown source id refuses. That is what killed the live
        Atlantis draft -- it quoted a sentence sitting verbatim in the shelf and
        credited an id this run never issued, and the door checked the label
        instead of the bytes, so eight honest lines parked on "quote is absent
        from the current source snapshot". The forgery is the quote, not the
        key: bytes no retrieved page holds still refuse, and a real sentence
        with a mistyped credit is re-pointed (research_engine.repoint_citations).
        """
        line, snapshot = self.proposed_line()
        forged_quote = copy.deepcopy(line)
        forged_quote["support"][0]["quote"] = "Save gives unlimited storage."
        forged_quote = research.draft_line(forged_quote)
        with self.assertRaisesRegex(ValueError, "on no page this run read"):
            research.validate_draft_evidence([forged_quote], snapshot)
        invented_id = copy.deepcopy(line)
        original_quote = invented_id["support"][0]["quote"]
        invented_id["support"][0]["source_id"] = "source-forged"
        invented_id = research.draft_line(invented_id)
        research.validate_draft_evidence([invented_id], snapshot)
        self.assertNotEqual(invented_id["support"][0]["source_id"],
                            "source-forged")
        self.assertEqual(invented_id["support"][0]["quote"], original_quote)
        self.assertEqual(invented_id["text"], line["text"])
        tampered = research.draft_line(copy.deepcopy(line))
        tampered["text"] = tampered["text"] + " (and only in editor mode)"
        with self.assertRaisesRegex(ValueError, "changed after drafting"):
            research.validate_draft_evidence([tampered], snapshot)

    def test_a_moved_excerpt_invalidates_every_citation_to_it(self):
        """A page that changed is judged by its words, not by its key.

        research_engine.evidence_sources derives the source id from the excerpt's
        own content, so a page that grew or shrank carries a different id and the
        citation's old id is no longer one this run retrieved. What happens next
        is the difference between a receipt and a forgery: if the quoted sentence
        is still on the page (it only grew), the credit is re-pointed and the
        draft stands -- refusing there would throw away true evidence over a hash,
        which is what the Atlantis run did on 2026-12-16. If the sentence is gone
        (the page was cut), nothing holds the bytes and the citation refuses.
        """
        line, snapshot = self.proposed_line()
        grew = copy.deepcopy(snapshot)
        grew["facts"][0]["text"] = grew["facts"][0]["text"] + " Context changed."
        kept = copy.deepcopy(line)
        research.validate_draft_evidence([kept], grew)
        self.assertNotEqual(kept["support"][0]["source_id"],
                            line["support"][0]["source_id"])
        self.assertEqual(kept["support"][0]["quote"], line["support"][0]["quote"])
        for mutate in (lambda t: t[:12],
                       lambda t: t.replace("Save", "Delete")):
            changed = copy.deepcopy(snapshot)
            changed["facts"][0]["text"] = mutate(changed["facts"][0]["text"])
            with self.assertRaisesRegex(ValueError, "on no page this run read"):
                research.validate_draft_evidence([copy.deepcopy(line)], changed)

    def test_narration_and_shot_mutations_require_new_evidence_proposal(self):
        line, snapshot = self.proposed_line()
        for key, value in (("text", "Save to get unlimited storage."),
                           ("demonstration_required", {"starting_state": "Abstract tunnel", "action": "Spin", "observable_result": "Glow"})):
            changed = copy.deepcopy(line)
            changed[key] = value
            with self.assertRaisesRegex(ValueError, "changed after drafting"):
                research.validate_draft_evidence([changed], snapshot)

    def stamped_lines(self, line, scores):
        """Evidence-bound lines carrying the critic's 1-5 read, the shape
        main.critic_pass hands the storyboard writer: the stamp goes on AFTER
        draft_line, because it is not part of what a claim must prove."""
        rows = []
        for _n, _sc in enumerate(scores):
            row = copy.deepcopy(line)
            row["section"] = ("hook", "method", "step", "step", "proof", "cta")[_n]
            row["text"] = ("Click Save to store the current document, then "
                           f"read the title bar on screen {chr(65 + _n)}.")
            rows.append(dict(research.draft_line(row), teach=_sc))
        return rows

    def stamped_plan(self, scores):
        """The plan a reviewed edition is read from: written by the real
        writer, then given the demonstration a human would attach."""
        line, snapshot = self.proposed_line()
        research.storyboard_path(self.plan["topic"]).unlink()
        path = research.write_storyboard_draft(
            self.plan["topic"], "Tech", "test-en", "en",
            self.stamped_lines(line, scores), self.plan["metadata"], snapshot)
        plan = json.loads(path.read_text(encoding="utf-8"))
        for row in plan["lines"]:
            row["demonstration"] = copy.deepcopy(
                self.plan["lines"][0]["demonstration"])
        return plan

    def test_critic_stamp_survives_the_storyboard_and_decides_the_floor(self):
        scores = [2, 4, 4, 4, 4, 1]
        plan = self.stamped_plan(scores)
        self.assertEqual([row.get("teach", {}).get("score") for row in plan["lines"]],
                         scores)
        research.validate_storyboard(plan)
        script = research.storyboard_script(plan)
        self.assertEqual([row.get("teach") for row in script], scores)
        ok, detail = quality_gate.teach_floor(
            script, [row["text"] for row in script], self.plan["topic"])
        self.assertTrue(ok, detail)
        self.assertTrue(detail.startswith("critic taught"), detail)
        # The teeth of the seam: the SAME words with no stamp are judged by
        # counting, which is the reward the evidence lane exists to close.
        plain = [dict(row) for row in script]
        for row in plain:
            row.pop("teach")
        fallback_ok, fallback = quality_gate.teach_floor(
            plain, [row["text"] for row in plain], self.plan["topic"])
        self.assertFalse(fallback_ok, fallback)
        self.assertTrue(fallback.startswith("teach "), fallback)

    def test_planted_forged_teaching_stamp_is_refused_out_loud(self):
        plan = self.stamped_plan([2, 4, 4, 4, 4, 1])
        for score in (5, 0, 9, "4", None, True):
            bad = copy.deepcopy(plan)
            bad["lines"][0]["teach"]["score"] = score
            with self.assertRaisesRegex(ValueError, "teaching stamp"):
                research.validate_storyboard(bad)
            self.assertEqual(research.teach_of(bad["lines"][0]), 0, score)
        extra = copy.deepcopy(plan)
        extra["lines"][0]["teach"]["by"] = "me"
        with self.assertRaisesRegex(ValueError, "teaching stamp"):
            research.validate_storyboard(extra)
        moved = copy.deepcopy(plan)
        moved["lines"][1]["text"] = "Click Save and the document prints money."
        with self.assertRaisesRegex(ValueError, "teaching stamp"):
            research.validate_storyboard(moved)
        research.validate_storyboard(plan)

    def test_quote_integrity_is_not_semantic_approval(self):
        line, snapshot = self.proposed_line()
        line["text"] = "Save gives unlimited storage."
        line = research.draft_line(line)
        research.validate_draft_evidence([line], snapshot)
        research.storyboard_path(self.plan["topic"]).unlink()
        path = research.write_storyboard_draft(self.plan["topic"], "Tech", "test-en", "en", [line], self.plan["metadata"], snapshot)
        self.assertFalse(path.with_suffix(".review.json").exists())
        with self.assertRaises(RuntimeError):
            research.load_storyboard(self.plan["topic"])

    def test_critic_uses_passed_snapshot_without_cache_drift(self):
        line, snapshot = self.proposed_line()
        ns = functions_from("script_ai.py", {"_receipt_block", "_audit_prompt",
                                             "_loop_block"})
        with patch.object(research, "load_cached", side_effect=AssertionError("Cache drift forbidden")):
            prompt = ns["_audit_prompt"]([line], self.plan["topic"], research=snapshot)
        self.assertIn(line["support"][0]["source_id"], prompt)
        self.assertIn("demonstration_required", prompt)
        self.assertIn("NEW evidence", prompt)

    def test_critic_replaces_whole_binding_and_rejects_text_only_fixes(self):
        line, snapshot = self.proposed_line()
        ns = functions_from("script_ai.py", {"_audit_result"})
        main = functions_from("main.py", {"_apply_audit_fixes", "_repair_better",
                                  "_quantity_is_honest"})
        replacement = copy.deepcopy(line)
        replacement["text"] = "Click Save; the current document is stored."
        replacement["demonstration_required"]["action"] = "Show Save click in the fixture editor"
        for value in ("New unsupported words", {"text": "New words"}):
            result = ns["_audit_result"]({"scores": [5], "fixes": {"0": value}}, [line], snapshot)
            self.assertFalse(result["replacements"])
            self.assertTrue(result["rejected"])
        result = ns["_audit_result"]({"scores": [5], "fixes": {"0": replacement}}, [line], snapshot)
        script = [copy.deepcopy(line)]
        self.assertEqual(main["_apply_audit_fixes"](script, result, "Fixture", "Tech"), {0})
        self.assertNotEqual(script[0]["_draft_binding"], line["_draft_binding"])
        research.validate_draft_evidence(script, snapshot)
        script[0]["_storyboard"] = {"sha256": "reviewed"}
        with self.assertRaisesRegex(RuntimeError, "cannot be rewritten"):
            main["_apply_audit_fixes"](script, result, "Fixture", "Tech")

    def test_evidence_critic_scores_once_and_skips_numeric_rounds(self):
        line, snapshot = self.proposed_line()
        audit = Mock(return_value={"scores": [4], "replacements": {},
                                   "rejected": {"0": "quote is absent"}})
        ns = functions_from("main.py", {"critic_pass", "_apply_audit_fixes",
                                "_repair_better", "_quantity_is_honest"})
        with patch.dict(sys.modules, {"script_ai": types.SimpleNamespace(audit_script=audit)}):
            result = ns["critic_pass"]([line], "Fixture", "Tech", research=snapshot)
        audit.assert_called_once()
        self.assertEqual(audit.call_args.kwargs.get("research"), snapshot)
        self.assertEqual(audit.call_args.args, ([line], "Fixture", "Tech"))
        self.assertEqual(result[0]["_draft_binding"], line["_draft_binding"])
        # A score for a rewrite the harness threw out describes words that are
        # not in the draft, so it must not become the line's teaching stamp.
        self.assertNotIn("teach", result[0])
        accepted, fresh = self.proposed_line()
        kept = Mock(return_value={"scores": [4], "replacements": {},
                                  "rejected": {}})
        with patch.dict(sys.modules, {"script_ai": types.SimpleNamespace(audit_script=kept)}):
            stamped = ns["critic_pass"]([accepted], "Fixture", "Tech",
                                        research=fresh)
        self.assertEqual(stamped[0]["teach"], 4)
        # teach_floor only counts the critic's read when the line carries it;
        # an unstamped draft silently falls back to counting words instead.
        research.validate_draft_evidence(stamped, fresh)

    def test_park_record_carries_the_sealed_read_and_drops_a_changed_line(self):
        line, _snapshot = self.proposed_line()
        ns = functions_from("main.py", {"_park_line"})
        row = dict(research.draft_line(line))
        row["teach"] = research.teach_seal(row, 4)
        stored = ns["_park_line"](copy.deepcopy(row))
        # A park that loses the score makes every repair re-buy the model call,
        # and on a capped brain the repair dies before it can write anything.
        self.assertEqual(research.teach_of(stored), 4)
        edited = copy.deepcopy(row)
        edited["text"] = "Click Save and the document prints money."
        # The stamp was earned on other words, so it may not follow them here:
        # a repaired line inherits a verdict it never received.
        self.assertNotIn("teach", ns["_park_line"](edited))
        rejected = dict(row)
        rejected["support"] = [{"source_id": "source-none", "quote": "absent"}]
        # A line the contract will not vouch for cannot carry a teaching read
        # either, and the fallback that stores its words must say so.
        self.assertNotIn("teach", ns["_park_line"](rejected))

    def test_planted_forged_score_cannot_dodge_the_critic_call(self):
        line, snapshot = self.proposed_line()
        rows = []
        for _section in ("hook", "step"):
            row = dict(research.draft_line({**line, "section": _section}))
            row["teach"] = research.teach_seal(row, 4)
            rows.append(row)
        ns = functions_from("main.py", {"critic_pass", "_apply_audit_fixes",
                                        "_repair_better", "_quantity_is_honest"})
        quiet = Mock()
        with patch.dict(sys.modules, {"script_ai": types.SimpleNamespace(audit_script=quiet)}):
            kept = ns["critic_pass"](copy.deepcopy(rows), "Fixture", "Tech",
                                     research=snapshot)
        # Words the critic already graded, still sealed: the read is reused and
        # the call is not paid for twice.
        quiet.assert_not_called()
        self.assertEqual([research.teach_of(row) for row in kept], [4, 4])
        forged = copy.deepcopy(rows)
        forged[0]["teach"] = {"score": 5, "seal": "0" * 16}
        ask = Mock(return_value={"scores": [4, 4], "replacements": {},
                                "rejected": {}})
        with patch.dict(sys.modules, {"script_ai": types.SimpleNamespace(audit_script=ask)}):
            ns["critic_pass"](forged, "Fixture", "Tech", research=snapshot)
        ask.assert_called_once()

    def test_research_keeps_conditions_and_does_not_pick_unrelated_digits(self):
        paragraph = "Fixture editor saves the document when Save is selected. This works only in editor mode, and offline documents are not synchronized until a connection is restored."
        page = "<head><title>Fixture saves everything for free</title>" + "x" * 800 + "</head>"
        page += "<p>There are 32 characters in an unrelated token.</p><p>" + paragraph + "</p>"
        response = types.SimpleNamespace(status_code=200, text=page)
        search = types.SimpleNamespace(status_code=200, text='<a href="https://example.invalid/manual">manual</a>')
        with patch.object(research, "_web_post", return_value=search), patch.object(research, "_web_get", return_value=response):
            facts, _ = research._web_facts("Fixture editor 32")
        self.assertEqual([fact["text"] for fact in facts], [paragraph])

    def test_a_search_redirect_is_read_as_the_page_it_names(self):
        """Measured 2026-12-15 23:24: lite.duckduckgo answered the topic
        "Earning money with Ai !" with HTTP 303, an empty body and a Location
        naming the article it judged the query belonged to. The lane called
        that "search http 303" and returned nothing, so the topic died at the
        evidence door with zero excerpts while the same words without the "!"
        returned a normal result list. A redirect is an answer, not a refusal
        -- and it is followed through the same address gate as any other read.
        """
        paragraph = "Fixture editor exports the storyboard only after every line carries a demonstration. Anyone can skip that step in the settings pane."
        page = "<head><title>Fixture editor manual</title>" + "x" * 800 + "</head>"
        page += "<p>" + paragraph + "</p>"
        jump = types.SimpleNamespace(
            status_code=303, text="", headers={"Location": "https://example.invalid/how-to/fixture-editor"})
        with patch.object(research, "_web_post", return_value=jump), \
                patch.object(research, "_web_get",
                             return_value=types.SimpleNamespace(status_code=200, text=page)) as reader:
            facts, why = research._web_facts("Fixture editor 32")
        self.assertEqual([fact["text"] for fact in facts], [paragraph])
        self.assertEqual(reader.call_args[0][0],
                         "https://example.invalid/how-to/fixture-editor")

        # PLANTED: a redirect with no target is still an honest empty, not a
        # silent pass -- the caller must hear why the topic has no evidence.
        with patch.object(research, "_web_post", return_value=types.SimpleNamespace(
                status_code=303, text="", headers={})), \
                patch.object(research, "_web_get", new=Mock()) as silent:
            empty, why = research._web_facts("Fixture editor 32")
        self.assertEqual(empty, [])
        self.assertIn("303", why)
        silent.assert_not_called()

        # PLANTED: the search engine's own redirect is not an article.
        with patch.object(research, "_web_post", return_value=types.SimpleNamespace(
                status_code=303, text="",
                headers={"Location": "https://lite.duckduckgo.com/lite/?q=fixture"})), \
                patch.object(research, "_web_get", new=Mock()) as loop:
            empty, _ = research._web_facts("Fixture editor 32")
        self.assertEqual(empty, [])
        loop.assert_not_called()

        # PLANTED: a Location that is not a web address is never handed to the
        # reader -- file:// and javascript: ride the same field as http.
        with patch.object(research, "_web_post", return_value=types.SimpleNamespace(
                status_code=302, text="",
                headers={"Location": "file:///C:/Users/youssef/.env"})), \
                patch.object(research, "_web_get", new=Mock()) as noscheme:
            empty, why = research._web_facts("Fixture editor 32")
        self.assertEqual(empty, [])
        self.assertIn("302", why)
        noscheme.assert_not_called()

        # PLANTED: a redirect to the machine's own address space is refused by
        # the reader that every hop goes through, before a socket opens. This is
        # why the jump is followed by hand instead of with allow_redirects=True.
        self.assertRaises(ValueError, research._web_get,
                          "http://169.254.169.254/latest/meta-data/")
        with patch.object(research, "_web_post", return_value=types.SimpleNamespace(
                status_code=302, text="",
                headers={"Location": "http://169.254.169.254/latest/meta-data/"})), \
                patch.object(research, "_web_get",
                             side_effect=ValueError("unsafe web destination")) as gate:
            empty, _ = research._web_facts("Fixture editor 32")
        self.assertEqual(empty, [])
        self.assertEqual(gate.call_args[0][0],
                         "http://169.254.169.254/latest/meta-data/")

    def test_extracted_frames_do_not_count_as_successful_semantic_scores(self):
        frame = self.folder / "never-decoded.jpg"
        def extract(command, **kwargs):
            frame.write_bytes(b"fixture" * 400)
            return types.SimpleNamespace(returncode=0)
        for value in (0.0, float("nan"), None):
            model = types.SimpleNamespace(available=lambda: True,
                score_images=lambda text, paths: {paths[0]: value})
            with patch.dict(sys.modules, {"visual_matcher": model}), patch.object(qa_engine, "_run", side_effect=extract), patch("tempfile.mktemp", return_value=str(frame)), patch.object(qa_engine, "_probe_dark"):
                qa_engine.cross_match("never-opened.mp4", [{"text": "Save"}], [4])
            self.assertEqual(qa_engine.LAST_SEMANTIC_AUDIT["extracted"], 1)
            self.assertEqual(qa_engine.LAST_SEMANTIC_AUDIT["measured"], 0)
            self.assertEqual(qa_engine.LAST_SEMANTIC_AUDIT["unmeasured"], [0])
            self.assertIn("NOT MEASURED", qa_engine.LAST_SEMANTIC_AUDIT["detail"])

    def test_complete_semantic_scores_remain_telemetry_not_visual_proof(self):
        frame = self.folder / "never-decoded.jpg"
        def extract(command, **kwargs):
            frame.write_bytes(b"fixture" * 400)
            return types.SimpleNamespace(returncode=0)
        model = types.SimpleNamespace(available=lambda: True,
            score_images=lambda text, paths: {paths[0]: 0.25})
        with patch.dict(sys.modules, {"visual_matcher": model}), patch.object(qa_engine, "_run", side_effect=extract), patch("tempfile.mktemp", return_value=str(frame)):
            passes, scores = qa_engine.cross_match("never-opened.mp4", [{"text": "Save"}], [4])
        self.assertEqual((passes, scores), ([True], [0.25]))
        self.assertEqual(qa_engine.LAST_SEMANTIC_AUDIT["measured"], 1)
        self.assertIn("not demonstration verification", qa_engine.LAST_SEMANTIC_AUDIT["detail"])

    def test_explicit_evidence_gap_does_not_call_another_model(self):
        local = Mock(return_value=[])
        remote = Mock(side_effect=AssertionError("Do not shop for an answer after abstention"))
        ns = functions_from("script_ai.py", {"generate_ai_script"}, {
            "api_key": lambda: "", "_ollama_draft": local,
            "_openai_draft": remote}, real_globals=True)
        with patch.dict(os.environ, {"GROQ_API_KEY": ""}):
            result = ns["generate_ai_script"]("Fixture", "Tech")
        self.assertEqual(result, [])
        local.assert_called_once()
        remote.assert_not_called()

    def test_research_redirect_does_not_change_subject(self):
        import requests
        responses = [types.SimpleNamespace(json=lambda: ["Shamani", ["Shamani"], [], []]),
                     types.SimpleNamespace(status_code=200, json=lambda: {"title": "Character class (Dungeons & Dragons)", "extract": "An unrelated character class with magical abilities.", "content_urls": {"desktop": {"page": "https://example.invalid/unrelated"}}})]
        with patch.object(research, "_entities", return_value=["Shamani"]), patch.object(requests, "get", side_effect=responses):
            facts, reason = research._wiki_facts("Shamani software")
        self.assertEqual(facts, [])
        self.assertIn("another subject", reason)

    # --- the figure teeth: measured on the 2026-12-16 ship shift, where a
    # script whose every number was sourced parked because "…can pay up to
    # $150." carried its full stop into the comparison, so the value read as
    # "150." and matched the excerpt's "150" nowhere. These cases keep the fix
    # honest in both directions: punctuation is trimmed, invention is not.

    REAL_EXCERPT = ("Affiliates earn up to $150 per qualified referral when a "
                    "new merchant signs up for a Basic, Grow, or Advanced plan "
                    "through their link, with amounts varying by the referral's "
                    "location.")

    def test_a_sourced_figure_end_of_sentence_is_not_an_invention(self):
        import storyboard_review as SR
        self.assertEqual(SR.numbers_concord(
            "Post that link in a blog post; each qualified sign-up can pay up to $150.",
            [self.REAL_EXCERPT]), [])

    def test_a_figure_the_excerpt_never_reads_is_still_an_invention(self):
        import storyboard_review as SR
        off = SR.numbers_concord(
            "Post that link in a blog post; each sign-up pays up to $999.",
            [self.REAL_EXCERPT])
        self.assertEqual([t.strip(". ") for t in off], ["$999"])

    def test_a_moved_decimal_point_is_still_an_invention(self):
        import storyboard_review as SR
        self.assertTrue(SR.numbers_concord(
            "US advertisers will spend $138.1 billion on this in 2026.",
            ["US advertisers will spend $13.81 billion on affiliate marketing."]))

    def test_a_figure_without_its_unit_is_still_an_invention(self):
        import storyboard_review as SR
        self.assertTrue(SR.numbers_concord(
            "The box runs at 40 watts flat.",
            ["The module delivers from 40 to 67 AI TOPs of compute."]))

    def test_digit_groups_are_the_same_number_however_the_page_writes_them(self):
        import storyboard_review as SR
        self.assertEqual(SR.numbers_concord("It draws 2,400 W.",
                                           ["The board draws 2,400 W at stock clocks."]), [])
        self.assertEqual(SR.numbers_concord("It draws 2400 W.",
                                           ["The board draws 2,400 W at stock clocks."]), [])

    def test_the_clip_figure_carries_no_trailing_punctuation(self):
        # cited_figure names what the viewer will see, and it is fed to the
        # clip pool as a search term; "$150." finds no caption that says $150.
        import storyboard_review as SR
        self.assertEqual(SR.cited_figure(
            "Post that link; each sign-up can pay up to $150.",
            [self.REAL_EXCERPT]), "$150")


if __name__ == "__main__":
    try:
        unittest.main(verbosity=2)
    finally:
        SANDBOX.cleanup()
