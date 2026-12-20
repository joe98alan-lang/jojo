import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import clip_engine
import clip_publication as CP
import clip_publisher as PUB


def verified_export(state_dir, tag="clip", source_bytes=b"publisher source fixture"):
    """Write a real source, engine-valid export receipt and project ledger under JOJO_STATE_DIR."""
    source = Path(state_dir) / "source.mp4"
    source.write_bytes(source_bytes)
    source_hash = CP.file_sha256(source)
    folder = CP.state_root().parent / "exports" / source_hash
    folder.mkdir(parents=True, exist_ok=True)
    export = folder / f"{tag}.mp4"
    export.write_bytes(b"publisher export fixture")
    captions = folder / f"{tag}.srt"
    captions.write_text("1\n00:00:00,000 --> 00:00:01,000\noffline\n", encoding="utf-8")
    receipt_path = folder / f"{tag}.json"
    project = {
        "v": 1, "revision": 0, "id": source_hash, "source": str(source),
        "title": "Publisher fixture", "url": "", "duration": 10.0,
        "width": 640, "height": 360, "fps": 30.0, "has_audio": True,
        "rights": {"basis": "owned", "note": "Synthetic publisher test"},
        "transcript": {}, "candidates": [{"id": "cut", "start": 0.0, "end": 3.0,
                                          "title": "Publisher excerpt", "reason": "Unit fixture"}],
        "edits": {}, "exports": [],
    }
    edit = {"candidate_id": "cut", "start": 0.0, "end": 3.0, "title": "Publisher excerpt",
            "layout": "portrait-fit", "crop_x": 0.5, "captions": True, "font_size": 48,
            "approved": True, "selected": True,
            "caption_segments": [{"start": 0.0, "end": 1.0, "text": "offline"}]}
    record = {
        "v": 1, "status": "exported", "source_id": source_hash, "created_at": 1.0,
        "source": str(source), "rights": copy.deepcopy(project["rights"]), "edit": edit,
        "source_offsets": {"start": 0.0, "end": 3.0},
        "checks": {"full_decode": True, "duration": 3.0, "expected_duration": 3.0,
                   "duration_tolerance": 0.15, "width": 720, "height": 1280,
                   "has_audio": True, "frames": 90, "bytes": export.stat().st_size},
        "files": [str(export), str(captions), str(receipt_path)],
        "output_sha256": {str(export): CP.file_sha256(export),
                          str(captions): CP.file_sha256(captions)},
    }
    project["edits"]["cut"] = copy.deepcopy(edit)
    project["exports"].append(copy.deepcopy(record))
    clip_engine.save_project(project)
    receipt_path.write_text(json.dumps(record), encoding="utf-8")
    return source, source_hash, export, record["output_sha256"][str(export)]


class PublisherTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="jojo-publisher-")
        self.addCleanup(self.temporary.cleanup)
        env = mock.patch.dict(os.environ, {"JOJO_STATE_DIR": self.temporary.name, "JOJO_TEST": "1"})
        env.start()
        self.addCleanup(env.stop)
        self.channel = "UC" + "O" * 22
        self.source, self.source_hash, self.export, self.export_hash = verified_export(self.temporary.name)

    def approval(self, export_hash=None):
        return {str(self.export): {"approved": True, "actor": "owner", "scope": "publish_youtube",
                                   "channel_id": self.channel, "source_sha256": self.source_hash,
                                   "export_sha256": export_hash or self.export_hash}}

    def test_approved_export_publishes_once_and_returns_platform_id(self):
        calls = []

        def uploader(service, path, receipt, claim):
            calls.append((service, path, receipt["edit"]["title"], claim["claim_token"]))
            return "yt-video-1"

        result = PUB.publish([str(self.export)], self.approval(), self.channel,
                             youtube_service="fake", youtube_uploader=uploader)
        self.assertEqual(result[0]["destinations"][0]["status"], "published")
        self.assertEqual(result[0]["destinations"][0]["platform_id"], "yt-video-1")
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0][3])
        self.assertEqual(PUB.status(self.export, self.channel)["platform_id"], "yt-video-1")

    def test_the_publisher_holds_the_only_lease_and_hands_it_to_the_uploader(self):
        seen = []

        def uploader(service, path, receipt, claim):
            self.assertTrue(claim["claimed"])
            with self.assertRaises(CP.PublicationError):
                CP.claim_export(self.channel, path)
            seen.append(claim["claim_token"])
            CP.complete_export(claim, "yt-single-lease")
            return "yt-single-lease"

        result = PUB.publish([str(self.export)], self.approval(), self.channel,
                             youtube_service="fake", youtube_uploader=uploader)
        self.assertEqual(result[0]["destinations"][0]["status"], "published")
        self.assertEqual(result[0]["destinations"][0]["platform_id"], "yt-single-lease")
        self.assertEqual(len(seen), 1)
        self.assertEqual(PUB.status(self.export, self.channel)["platform_id"], "yt-single-lease")

    def test_a_late_ledger_id_still_decides_the_reported_outcome(self):
        def uploader(service, path, receipt, claim):
            CP.complete_export(claim, "yt-ledger-wins")
            return "yt-stale-return"

        result = PUB.publish([str(self.export)], self.approval(), self.channel,
                             youtube_service="fake", youtube_uploader=uploader)
        self.assertEqual(result[0]["destinations"][0]["status"], "uncertain")
        self.assertEqual(result[0]["destinations"][0]["platform_id"], "yt-ledger-wins")

    def test_retry_of_shipped_export_does_not_call_the_platform_again(self):
        calls = []

        def uploader(*args):
            calls.append(args)
            return "yt-video-1"

        first = PUB.publish([str(self.export)], self.approval(), self.channel,
                            youtube_service="fake", youtube_uploader=uploader)
        second = PUB.publish([str(self.export)], self.approval(), self.channel,
                             youtube_service="fake", youtube_uploader=uploader)
        self.assertEqual(len(calls), 1)
        self.assertEqual(first[0]["destinations"][0]["status"], "published")
        self.assertEqual(second[0]["destinations"][0]["status"], "published")
        self.assertEqual(second[0]["destinations"][0]["platform_id"], "yt-video-1")

    def test_byte_change_or_wrong_channel_refuses_before_platform_call(self):
        def forbidden(*args):
            raise AssertionError("Platform was called before byte and channel approval")

        original = self.export.read_bytes()
        self.export.write_bytes(b"changed export bytes")
        result = PUB.publish([str(self.export)], self.approval(), self.channel,
                             youtube_service="fake", youtube_uploader=forbidden)
        self.assertEqual(result[0]["destinations"][0]["status"], "blocked")
        self.export.write_bytes(original)
        result = PUB.publish([str(self.export)], self.approval(), "UC_WRONG",
                             youtube_service="fake", youtube_uploader=forbidden)
        self.assertEqual(result[0]["destinations"][0]["status"], "refused")

    def test_failed_upload_remains_reconcilable_and_does_not_claim_success(self):
        def uploader(service, path, receipt, claim):
            raise OSError("network stopped after the platform may have accepted it")

        result = PUB.publish([str(self.export)], self.approval(), self.channel,
                             youtube_service="fake", youtube_uploader=uploader)
        self.assertEqual(result[0]["destinations"][0]["status"], "uncertain")
        self.assertEqual(PUB.status(self.export, self.channel)["status"], "uncertain")

    def test_instagram_is_blocked_before_any_youtube_side_effect(self):
        def forbidden(*args):
            raise AssertionError("YouTube was called while Instagram was unsupported")

        with self.assertRaisesRegex(CP.PublicationError, "Instagram publication is not wired"):
            PUB.publish([str(self.export)], self.approval(), self.channel,
                        destinations=("youtube", "instagram"),
                        youtube_service="fake", youtube_uploader=forbidden)

    def policy(self, **overrides):
        base = {"authorized": True, "scope": "publish_auto_clips", "actor": "owner",
                "channel_id": self.channel, "source_sha256": self.source_hash,
                "authorized_at": "2026-12-06T00:00:00+00:00"}
        return {**base, **overrides}

    def test_standing_policy_binds_to_the_exact_export_bytes(self):
        approvals = PUB.build_approvals([str(self.export)], self.policy(), self.channel)
        approval = approvals[str(self.export)]
        self.assertEqual(approval["export_sha256"], self.export_hash)
        self.assertEqual(approval["source_sha256"], self.source_hash)
        self.assertEqual(approval["basis"], "standing_owner_policy")
        self.assertEqual(approval["scope"], "publish_auto_clips")

    def test_policy_that_does_not_match_channel_source_or_actor_is_not_an_approval(self):
        for label, broken in (("channel", {"channel_id": "UC" + "X" * 22}),
                              ("source", {"source_sha256": "f" * 64}),
                              ("unauthorised", {"authorized": False}),
                              ("anonymous", {"actor": ""}),
                              ("scope", {"scope": "publish_youtube"})):
            with self.subTest(case=label), self.assertRaises(CP.PublicationError):
                PUB.build_approvals([str(self.export)], self.policy(**broken), self.channel)
        with self.assertRaises(CP.PublicationError):
            PUB.build_approvals([str(self.export)], self.policy(), "")

    def test_signed_policy_publishes_once_and_a_retry_reads_the_durable_proof(self):
        calls = []

        def uploader(service, path, receipt, claim):
            calls.append(path)
            return "yt-policy-1"

        approvals = PUB.build_approvals([str(self.export)], self.policy(), self.channel)
        first = PUB.publish([str(self.export)], approvals, self.channel,
                            youtube_service="fake", youtube_uploader=uploader)
        second = PUB.publish([str(self.export)], approvals, self.channel,
                             youtube_service="fake", youtube_uploader=uploader)
        self.assertEqual(len(calls), 1)
        self.assertEqual(first[0]["destinations"][0]["status"], "published")
        self.assertEqual(second[0]["destinations"][0]["platform_id"], "yt-policy-1")
        consent = CP.get_order(self.channel, self.source_hash, self.export_hash)["consent"]
        self.assertEqual(consent["scope"], "publish_auto_clips")
        self.assertEqual(consent["actor"], "owner")


if __name__ == "__main__":
    unittest.main(verbosity=2)
