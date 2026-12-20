"""Isolated publication-safety tests.  No network, credentials, or live state.

Run: JOJO_TEST=1 python -m unittest -v test_publication_safety
Every state path is under a TemporaryDirectory selected by JOJO_STATE_DIR.
"""
import ast
import copy
import concurrent.futures
import datetime as dt
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ["JOJO_TEST"] = "1"
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import clip_publication as CP
import outbox
import safe_state
import upload_engine


def video_bytes(tag: bytes) -> bytes:
    """Bytes for a fixture that stands in for a finished video.

    The muzzle refuses anything under upload_engine.MIN_UPLOAD_BYTES, because a
    mux that died mid-write must never reach the channel. Every file this suite
    hands the real upload call is therefore sized like a video, and the tag
    stays at the front so a digest still moves when a test means it to.
    """
    return bytes(tag) + b"\0" * max(0, 2 * 1024 * 1024 - len(tag))


class SandboxCase(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="jojo-publication-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.env = mock.patch.dict(os.environ, {
            "JOJO_TEST": "1", "JOJO_STATE_DIR": str(self.root),
        }, clear=False)
        self.env.start()
        self.addCleanup(self.env.stop)
        for name in ("YOUTUBE_CHANNEL_ID", "YT_EXPECTED_CHANNEL_ID",
                     "EXPECTED_YOUTUBE_CHANNEL_ID", "JOJO_CHANNEL_ID",
                     "JOJO_CHANNEL", "JOJO_GATE_UNAVAILABLE"):
            os.environ.pop(name, None)
        self.outbox_patch = mock.patch.object(outbox, "OUTPUT_DIR", self.root / "outbox")
        self.outbox_patch.start()
        self.addCleanup(self.outbox_patch.stop)
        self.error_patch = mock.patch.object(safe_state, "_ERROR_LOG",
                                             self.root / "errors.log")
        self.error_patch.start()
        self.addCleanup(self.error_patch.stop)


class PublicationOrderTests(SandboxCase):
    CHANNEL = "UC_PUBLICATION_TEST"
    SOURCE = "a" * 64
    EXPORT = "b" * 64

    def consent(self, channel=None, source=None, export=None, **extra):
        value = {
            "approved": True,
            "channel_id": channel or self.CHANNEL,
            "source_sha256": source or self.SOURCE,
            "export_sha256": export or self.EXPORT,
            "actor": "offline-unit-test",
        }
        value.update(extra)
        return value

    def create(self, **kwargs):
        return CP.create_order(self.CHANNEL, self.SOURCE, self.EXPORT,
                               consent=self.consent(), **kwargs)

    def test_identity_binds_channel_source_and_export_bytes(self):
        base = CP.publication_id(self.CHANNEL, self.SOURCE, self.EXPORT)
        self.assertRegex(base, r"^[0-9a-f]{64}$")
        self.assertEqual(base, CP.publication_id(self.CHANNEL, self.SOURCE, self.EXPORT))
        self.assertNotEqual(base, CP.publication_id("UC_OTHER", self.SOURCE, self.EXPORT))
        self.assertNotEqual(base, CP.publication_id(self.CHANNEL, "c" * 64, self.EXPORT))
        self.assertNotEqual(base, CP.publication_id(self.CHANNEL, self.SOURCE, "d" * 64))

    def test_explicit_matching_target_consent_is_required(self):
        for consent in (None, True, {}, {"approved": False},
                        self.consent(channel="UC_WRONG"),
                        self.consent(source="c" * 64),
                        self.consent(export="d" * 64)):
            with self.subTest(consent=consent):
                with self.assertRaises(CP.PublicationError):
                    CP.create_order(self.CHANNEL, self.SOURCE, self.EXPORT, consent=consent)
        self.assertFalse(CP.state_path(self.CHANNEL).exists())

    def test_order_is_durable_idempotent_and_byte_bounded(self):
        now = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
        order = self.create(now=now, title="Offline clip", export_path="clip.mp4")
        self.assertEqual(order["state"], "intent")
        self.assertEqual(order["attempts"], 0)
        self.assertEqual(order["next_try"], "")
        path = CP.state_path(self.CHANNEL)
        raw = path.read_bytes()
        self.assertLessEqual(len(raw), CP.MAX_STATE_BYTES)
        self.assertEqual(json.loads(raw)["orders"][order["id"]]["consent"]["approved"], True)
        again = self.create(now=now + dt.timedelta(days=1))
        self.assertEqual(again["created_at"], order["created_at"])
        self.assertEqual(path.read_bytes(), raw)
        with self.assertRaises(CP.PublicationError):
            self.create(title="x" * 501)

    def test_nested_consent_target_is_bound_to_the_same_identity(self):
        target = self.consent()
        order = CP.create_order(
            self.CHANNEL, self.SOURCE, self.EXPORT,
            consent={"approved": True, "target": target, "actor": "owner"})
        self.assertEqual(order["consent"]["channel_id"], self.CHANNEL)
        self.assertEqual(order["consent"]["source_sha256"], self.SOURCE)
        self.assertEqual(order["consent"]["export_sha256"], self.EXPORT)

    def test_aggregate_byte_and_order_count_bounds_preserve_existing_proof(self):
        self.create()
        path = CP.state_path(self.CHANNEL)
        original = path.read_bytes()
        with mock.patch.object(CP, "MAX_STATE_BYTES", len(original) + 16):
            with self.assertRaisesRegex(CP.PublicationError, "byte bound"):
                CP.create_order(self.CHANNEL, "c" * 64, self.EXPORT,
                                consent=self.consent(source="c" * 64))
        self.assertEqual(path.read_bytes(), original)
        with mock.patch.object(CP, "MAX_ORDERS", 1):
            with self.assertRaisesRegex(CP.PublicationError, "count bound"):
                CP.create_order(self.CHANNEL, "c" * 64, self.EXPORT,
                                consent=self.consent(source="c" * 64))
        self.assertEqual(path.read_bytes(), original)

    def test_lock_failure_refuses_without_creating_state(self):
        with mock.patch.object(CP, "_lock_try", side_effect=OSError("planted lock")), \
                mock.patch.object(CP.time, "monotonic", side_effect=[0.0, 6.0]):
            with self.assertRaisesRegex(CP.PublicationError, "locked by another process"):
                self.create()
        self.assertFalse(CP.state_path(self.CHANNEL).exists())

    def test_atomic_claim_has_exactly_one_winner(self):
        self.create()
        now = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)

        def attempt(_index):
            try:
                return CP.claim(self.CHANNEL, self.SOURCE, self.EXPORT, now=now)
            except CP.PublicationRefused as exc:
                return exc.reason

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(attempt, range(8)))
        winners = [item for item in results if isinstance(item, dict)]
        self.assertEqual(len(winners), 1)
        self.assertEqual(winners[0]["attempts"], 1)
        self.assertTrue(winners[0]["claim_token"])
        self.assertEqual([item for item in results if not isinstance(item, dict)].count("claimed"), 7)

    def test_one_second_lease_does_not_expire_during_immediate_completion(self):
        now = dt.datetime(2026, 1, 1, 0, 0, 0, 900000,
                          tzinfo=dt.timezone.utc)
        self.create(now=now)
        claim = CP.claim(self.CHANNEL, self.SOURCE, self.EXPORT,
                         now=now, lease_seconds=1)
        shipped = CP.complete(self.CHANNEL, self.SOURCE, self.EXPORT,
                              claim_token=claim["claim_token"], video_id="VID_NOW",
                              now=now + dt.timedelta(milliseconds=50))
        self.assertEqual(shipped["state"], "shipped")

    def test_retry_time_and_max_attempts_are_enforced(self):
        now = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
        self.create(max_attempts=2, now=now)
        first = CP.claim(self.CHANNEL, self.SOURCE, self.EXPORT, now=now)
        CP.fail(self.CHANNEL, self.SOURCE, self.EXPORT,
                claim_token=first["claim_token"], error="known preflight failure",
                uncertain=False, retry_at=now + dt.timedelta(hours=1), now=now)
        with self.assertRaises(CP.PublicationRefused) as early:
            CP.claim(self.CHANNEL, self.SOURCE, self.EXPORT,
                     now=now + dt.timedelta(minutes=59))
        self.assertEqual(early.exception.reason, "not-due")
        second = CP.claim(self.CHANNEL, self.SOURCE, self.EXPORT,
                          now=now + dt.timedelta(hours=1))
        self.assertEqual(second["attempts"], 2)
        failed = CP.fail(self.CHANNEL, self.SOURCE, self.EXPORT,
                         claim_token=second["claim_token"], error="still failed",
                         uncertain=False, now=now + dt.timedelta(hours=1))
        self.assertEqual(failed["state"], "uncertain")
        with self.assertRaises(CP.PublicationRefused) as exhausted:
            CP.claim(self.CHANNEL, self.SOURCE, self.EXPORT,
                     now=now + dt.timedelta(days=1))
        self.assertEqual(exhausted.exception.reason, "uncertain")

    def test_expired_claim_becomes_uncertain_until_reconciled(self):
        now = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
        self.create(now=now)
        CP.claim(self.CHANNEL, self.SOURCE, self.EXPORT, now=now, lease_seconds=1)
        with self.assertRaises(CP.PublicationRefused) as expired:
            CP.claim(self.CHANNEL, self.SOURCE, self.EXPORT,
                     now=now + dt.timedelta(seconds=2))
        self.assertEqual(expired.exception.reason, "uncertain")
        with self.assertRaises(CP.PublicationRefused):
            CP.claim(self.CHANNEL, self.SOURCE, self.EXPORT,
                     now=now + dt.timedelta(seconds=3))
        unknown = CP.reconcile(self.CHANNEL, self.SOURCE, self.EXPORT,
                               now=now + dt.timedelta(seconds=3))
        self.assertEqual(unknown["state"], "uncertain")
        absent = CP.reconcile(self.CHANNEL, self.SOURCE, self.EXPORT,
                              confirmed_absent=True,
                              evidence="offline verifier attested no matching upload",
                              now=now + dt.timedelta(seconds=4))
        self.assertEqual(absent["state"], "intent")
        retry = CP.claim(self.CHANNEL, self.SOURCE, self.EXPORT,
                         now=now + dt.timedelta(seconds=4))
        shipped = CP.complete(self.CHANNEL, self.SOURCE, self.EXPORT,
                              claim_token=retry["claim_token"], video_id="VID_OFFLINE",
                              now=now + dt.timedelta(seconds=5))
        self.assertEqual(shipped["state"], "shipped")
        with self.assertRaises(CP.PublicationRefused):
            CP.claim(self.CHANNEL, self.SOURCE, self.EXPORT,
                     now=now + dt.timedelta(seconds=6))

    def test_uncertain_can_be_reconciled_to_shipped_with_attested_id(self):
        now = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
        self.create(now=now)
        claim = CP.claim(self.CHANNEL, self.SOURCE, self.EXPORT, now=now)
        CP.fail(self.CHANNEL, self.SOURCE, self.EXPORT,
                claim_token=claim["claim_token"], uncertain=True,
                error="response lost", now=now)
        shipped = CP.reconcile(self.CHANNEL, self.SOURCE, self.EXPORT,
                               video_id="VID_FOUND",
                               evidence="operator found the exact export on this channel",
                               now=now)
        self.assertEqual(shipped["state"], "shipped")
        self.assertEqual(shipped["video_id"], "VID_FOUND")

    def test_oversized_state_refuses_without_overwriting_it(self):
        path = CP.state_path(self.CHANNEL)
        path.parent.mkdir(parents=True)
        original = b"x" * (CP.MAX_STATE_BYTES + 1)
        path.write_bytes(original)
        with self.assertRaisesRegex(CP.PublicationError, "byte bound"):
            CP.claim(self.CHANNEL, self.SOURCE, self.EXPORT)
        self.assertEqual(path.read_bytes(), original)

    def test_corrupt_state_refuses_and_is_not_overwritten(self):
        self.create()
        path = CP.state_path(self.CHANNEL)
        path.write_bytes(b"{broken")
        with self.assertRaises(CP.PublicationError):
            CP.claim(self.CHANNEL, self.SOURCE, self.EXPORT)
        self.assertEqual(path.read_bytes(), b"{broken")

    def test_duplicate_keys_and_malformed_orders_never_erase_proof(self):
        self.create()
        path = CP.state_path(self.CHANNEL)
        valid = path.read_text(encoding="utf-8")
        duplicate = valid[:-1] + ',"orders":{}}'
        malformed = json.loads(valid)
        key = CP.publication_id(self.CHANNEL, self.SOURCE, self.EXPORT)
        malformed["orders"][key] = None
        for raw in (duplicate, json.dumps(malformed)):
            with self.subTest(raw=raw):
                path.write_text(raw, encoding="utf-8")
                with self.assertRaises(CP.PublicationError):
                    self.create()
                self.assertEqual(path.read_text(encoding="utf-8"), raw)

    def test_planted_fsync_and_replace_failures_are_durable_refusals(self):
        with mock.patch.object(CP.os, "fsync", side_effect=OSError("planted fsync")):
            with self.assertRaises(CP.PublicationError):
                self.create()
        self.assertFalse(CP.state_path(self.CHANNEL).exists())
        self.create()
        path = CP.state_path(self.CHANNEL)
        before = path.read_bytes()
        with mock.patch.object(CP.os, "replace", side_effect=OSError("planted replace")):
            with self.assertRaises(CP.PublicationError):
                CP.claim(self.CHANNEL, self.SOURCE, self.EXPORT)
        self.assertEqual(path.read_bytes(), before)


class FakeYouTube:
    def __init__(self, hook=None, error=None, response=None):
        self.hook = hook
        self.error = error
        self.response = response if response is not None else {"id": "VID_OFFLINE"}
        self.inserts = 0

    def videos(self):
        return self

    def insert(self, **kwargs):
        self.inserts += 1
        outer = self

        class Request:
            def execute(self):
                if outer.hook:
                    outer.hook()
                if outer.error:
                    raise outer.error
                return outer.response

        return Request()


class UploadSafetyTests(SandboxCase):
    TITLE = "A useful verified title for an offline publication test"

    def setUp(self):
        super().setUp()
        modules = {
            "content_gen": SimpleNamespace(
                title_taste=lambda title: (True, []),
                title_lint=lambda title: ("pass", []),
                with_site_promo=lambda text: text,
                with_disclaimer=lambda text, *a: text),
            "scout_engine": SimpleNamespace(_GAME_JUNK=[]),
            "failreceipt": SimpleNamespace(emit=lambda *a, **kw: None),
        }
        self.modules = mock.patch.dict(sys.modules, modules)
        self.modules.start()
        self.addCleanup(self.modules.stop)
        self.captions = mock.patch.object(upload_engine, "upload_captions",
                                          lambda *a, **kw: [])
        self.captions.start()
        self.addCleanup(self.captions.stop)
        self.video = self.root / "ordinary_final.mp4"
        self.video.write_bytes(video_bytes(b"offline fake video"))

    def upload(self, service, path=None):
        return upload_engine.upload_video(service, str(path or self.video),
                                          self.TITLE, "description", [])

    def test_background_auth_never_allows_browser_but_connect_does(self):
        sentinel = object()
        with mock.patch.object(upload_engine, "get_credentials", return_value=sentinel) as creds, \
                mock.patch("proc.build_google", return_value="service"):
            self.assertEqual(upload_engine.get_authenticated_service(timeout=9), "service")
            creds.assert_called_once_with(timeout=9, force_browser=False,
                                          allow_browser=False)
            upload_engine.get_authenticated_service(timeout=9, force_browser=True)
            creds.assert_called_with(timeout=9, force_browser=True, allow_browser=True)

    def test_outbox_refusal_prevents_any_youtube_insert(self):
        service = FakeYouTube()
        with mock.patch.object(outbox, "refusal", return_value="already shipped"):
            with self.assertRaisesRegex(RuntimeError, "DOUBLE-PUBLISH REFUSED"):
                self.upload(service)
        self.assertEqual(service.inserts, 0)

    def test_failed_intent_fsync_prevents_even_insert_construction(self):
        service = FakeYouTube()
        with mock.patch.object(outbox, "append_jsonl", return_value=False):
            with self.assertRaisesRegex(RuntimeError, "PUBLISH INTENT NOT DURABLE"):
                self.upload(service)
        self.assertEqual(service.inserts, 0)

    def test_intent_exception_prevents_any_youtube_insert(self):
        service = FakeYouTube()
        with mock.patch.object(outbox, "outbox_note",
                               side_effect=OSError("planted intent failure")):
            with self.assertRaisesRegex(RuntimeError, "PUBLISH INTENT NOT DURABLE"):
                self.upload(service)
        self.assertEqual(service.inserts, 0)

    def test_channel_scoped_intent_exists_before_insert_and_ships_after(self):
        os.environ["YOUTUBE_CHANNEL_ID"] = "UC_OFFLINE_SCOPE"
        seen = {}

        def hook():
            rows = [json.loads(line) for line in
                    (self.root / "outbox" / ".forge" / "outbox.jsonl").read_text().splitlines()]
            seen["last"] = rows[-1]

        service = FakeYouTube(hook=hook)
        self.assertEqual(self.upload(service), "VID_OFFLINE")
        self.assertEqual(seen["last"]["state"], "intent")
        self.assertEqual(seen["last"]["channel_id"], "UC_OFFLINE_SCOPE")
        rows = [json.loads(line) for line in
                (self.root / "outbox" / ".forge" / "outbox.jsonl").read_text().splitlines()]
        self.assertEqual([row["state"] for row in rows], ["intent", "shipped"])
        self.assertTrue(all(row["channel_id"] == "UC_OFFLINE_SCOPE" for row in rows))

    def test_crash_leaves_intent_and_retry_costs_zero_quota(self):
        with self.assertRaisesRegex(RuntimeError, "network died"):
            self.upload(FakeYouTube(error=RuntimeError("network died")))
        self.assertEqual(outbox.outbox_state(outbox.publish_key(str(self.video))), "intent")
        retry = FakeYouTube()
        with self.assertRaisesRegex(RuntimeError, "DOUBLE-PUBLISH REFUSED"):
            self.upload(retry)
        self.assertEqual(retry.inserts, 0)

    def test_failed_shipped_receipt_is_loud_and_never_reported_as_success(self):
        durable_note = outbox.outbox_note

        def note(key, state, **kwargs):
            return durable_note(key, state, **kwargs) if state == "intent" else False

        service = FakeYouTube()
        with mock.patch.object(outbox, "outbox_note", side_effect=note):
            with self.assertRaisesRegex(RuntimeError, "PUBLISH INTENT NOT DURABLE"):
                self.upload(service)
        self.assertEqual(service.inserts, 1)
        self.assertEqual(outbox.outbox_state(outbox.publish_key(str(self.video))), "intent")

    def test_dark_outbox_cannot_be_overridden_into_an_unrecorded_publish(self):
        os.environ["JOJO_GATE_UNAVAILABLE"] = "ship-anyway"
        service = FakeYouTube()
        with mock.patch.dict(sys.modules, {"outbox": None}):
            with self.assertRaisesRegex(RuntimeError, "Outbox dark at muzzle"):
                self.upload(service)
        self.assertEqual(service.inserts, 0)

    def clip_fixture(self):
        source = self.root / "source.mp4"
        source.write_bytes(video_bytes(b"offline source bytes"))
        source_hash = CP.file_sha256(source)
        folder = self.root / "clips" / "exports" / source_hash
        folder.mkdir(parents=True)
        export = folder / "clip.mp4"
        export.write_bytes(video_bytes(b"offline export bytes"))
        captions = folder / "clip.srt"
        captions.write_text("1\n00:00:00,000 --> 00:00:01,000\noffline\n",
                            encoding="utf-8")
        import clip_engine as engine
        receipt = folder / "clip.json"
        project = {
            "v": 1, "revision": 0, "id": source_hash, "source": str(source),
            "title": "Offline fixture", "url": "", "duration": 10.0,
            "width": 640, "height": 360, "fps": 30.0, "has_audio": True,
            "rights": {"basis": "owned", "note": "Synthetic unit fixture"},
            "transcript": {}, "candidates": [{"id": "cut", "start": 0.0, "end": 3.0,
                                              "title": "Offline test excerpt", "reason": "Unit fixture"}],
            "edits": {}, "exports": [],
        }
        edit = {"candidate_id": "cut", "start": 0.0, "end": 3.0,
                "title": "Offline test excerpt", "layout": "portrait-fit", "crop_x": 0.5,
                "captions": True, "font_size": 48, "approved": True, "selected": True,
                "caption_segments": [{"start": 0.0, "end": 1.0, "text": "offline"}]}
        record = {
            "v": 1, "status": "exported", "source_id": source_hash, "created_at": 1.0,
            "source": str(source), "rights": copy.deepcopy(project["rights"]),
            "edit": edit, "source_offsets": {"start": 0.0, "end": 3.0},
            "checks": {"full_decode": True, "duration": 3.0, "expected_duration": 3.0,
                       "duration_tolerance": 0.15, "width": 720, "height": 1280,
                       "has_audio": True, "frames": 90, "bytes": export.stat().st_size},
            "files": [str(export), str(captions), str(receipt)],
            "output_sha256": {str(export): CP.file_sha256(export),
                              str(captions): CP.file_sha256(captions)},
        }
        project["edits"]["cut"] = copy.deepcopy(edit)
        project["exports"].append(copy.deepcopy(record))
        engine.save_project(project)
        receipt.write_text(json.dumps(record), encoding="utf-8")
        return source, source_hash, export, CP.file_sha256(export)

    def test_verified_caption_handoff_returns_the_actual_srt(self):
        _source, _source_hash, export, _export_hash = self.clip_fixture()
        self.assertEqual(upload_engine._verified_adjacent_srt(str(export)),
                         export.with_suffix(".srt").read_text(encoding="utf-8"))

    def test_incomplete_or_changed_receipt_cannot_claim_publication(self):
        _source, source_hash, export, export_hash = self.clip_fixture()
        self.order_clip("UC_RIGHT", source_hash, export_hash, export)
        path = export.with_suffix(".json")
        original = json.loads(path.read_text(encoding="utf-8"))
        mutations = []
        for key in ("edit", "checks", "rights", "source_offsets"):
            changed = copy.deepcopy(original)
            changed.pop(key)
            mutations.append(changed)
        changed = copy.deepcopy(original)
        changed["checks"]["full_decode"] = False
        mutations.append(changed)
        changed = copy.deepcopy(original)
        changed["edit"]["approved"] = False
        mutations.append(changed)
        for changed in mutations:
            with self.subTest(receipt=changed):
                path.write_text(json.dumps(changed), encoding="utf-8")
                with self.assertRaises(CP.PublicationError):
                    CP.claim_export("UC_RIGHT", export)
        self.assertEqual(CP.get_order("UC_RIGHT", source_hash, export_hash)["attempts"], 0)

    def test_changed_captions_cannot_claim_publication(self):
        _source, source_hash, export, export_hash = self.clip_fixture()
        self.order_clip("UC_RIGHT", source_hash, export_hash, export)
        export.with_suffix(".srt").write_text("changed after verification", encoding="utf-8")
        with self.assertRaises(CP.PublicationError):
            CP.claim_export("UC_RIGHT", export)
        self.assertEqual(upload_engine._verified_adjacent_srt(str(export)), "")

    def test_expired_or_replaced_claim_cannot_start_upload(self):
        _source, source_hash, export, export_hash = self.clip_fixture()
        self.order_clip("UC_RIGHT", source_hash, export_hash, export)
        now = dt.datetime.now().astimezone()
        claimed = CP.claim("UC_RIGHT", source_hash, export_hash,
                           now=now - dt.timedelta(seconds=5), lease_seconds=1)
        with self.assertRaises(CP.PublicationRefused):
            CP.verify_claim(claimed, export)
        self.assertEqual(CP.get_order("UC_RIGHT", source_hash, export_hash)["state"], "uncertain")

    def order_clip(self, channel, source_hash, export_hash, export):
        return CP.create_order(channel, source_hash, export_hash,
                               consent={"approved": True, "channel_id": channel,
                                        "source_sha256": source_hash,
                                        "export_sha256": export_hash,
                                        "actor": "offline-unit-test"},
                               export_path=str(export))

    def test_clip_export_requires_matching_channel_order_before_insert(self):
        _source, source_hash, export, export_hash = self.clip_fixture()
        os.environ["YOUTUBE_CHANNEL_ID"] = "UC_RIGHT"
        self.order_clip("UC_WRONG", source_hash, export_hash, export)
        service = FakeYouTube()
        with self.assertRaisesRegex(RuntimeError, "No durable publication order"):
            self.upload(service, export)
        self.assertEqual(service.inserts, 0)

    def test_clip_export_requires_a_configured_exact_channel(self):
        _source, source_hash, export, export_hash = self.clip_fixture()
        self.order_clip("UC_RIGHT", source_hash, export_hash, export)
        service = FakeYouTube()
        with self.assertRaisesRegex(RuntimeError, "configure the exact YouTube channel ID"):
            self.upload(service, export)
        self.assertEqual(service.inserts, 0)
        self.assertEqual(CP.get_order("UC_RIGHT", source_hash, export_hash)["attempts"], 0)

    def test_clip_order_is_claimed_and_completed_atomically(self):
        _source, source_hash, export, export_hash = self.clip_fixture()
        os.environ["YOUTUBE_CHANNEL_ID"] = "UC_RIGHT"
        self.order_clip("UC_RIGHT", source_hash, export_hash, export)
        service = FakeYouTube()
        self.assertEqual(self.upload(service, export), "VID_OFFLINE")
        order = CP.get_order("UC_RIGHT", source_hash, export_hash)
        self.assertEqual(order["state"], "shipped")
        self.assertEqual(order["video_id"], "VID_OFFLINE")
        self.assertEqual(order["attempts"], 1)

    def test_changed_clip_bytes_invalidate_the_order_before_insert(self):
        _source, source_hash, export, export_hash = self.clip_fixture()
        os.environ["YOUTUBE_CHANNEL_ID"] = "UC_RIGHT"
        self.order_clip("UC_RIGHT", source_hash, export_hash, export)
        export.write_bytes(video_bytes(b"changed after consent"))
        service = FakeYouTube()
        with self.assertRaisesRegex(RuntimeError, "export bytes changed"):
            self.upload(service, export)
        self.assertEqual(service.inserts, 0)
        self.assertEqual(CP.get_order("UC_RIGHT", source_hash, export_hash)["attempts"], 0)

    def test_clip_change_after_claim_is_refused_before_intent_or_insert(self):
        _source, source_hash, export, export_hash = self.clip_fixture()
        os.environ["YOUTUBE_CHANNEL_ID"] = "UC_RIGHT"
        self.order_clip("UC_RIGHT", source_hash, export_hash, export)
        real_claim = CP.claim_export

        def claim_then_change(*args, **kwargs):
            claimed = real_claim(*args, **kwargs)
            export.write_bytes(video_bytes(b"changed after the atomic claim"))
            return claimed

        service = FakeYouTube()
        with mock.patch.object(CP, "claim_export", side_effect=claim_then_change):
            with self.assertRaisesRegex(RuntimeError, "Clip publication refused"):
                self.upload(service, export)
        self.assertEqual(service.inserts, 0)
        self.assertEqual(outbox.outbox_state(outbox.publish_key(str(export))), "")
        order = CP.get_order("UC_RIGHT", source_hash, export_hash)
        self.assertEqual(order["state"], "intent")
        self.assertEqual(order["attempts"], 1)
        self.assertEqual(order["claim_token"], "")

    def test_clip_upload_failure_is_uncertain_not_blindly_retryable(self):
        _source, source_hash, export, export_hash = self.clip_fixture()
        os.environ["YOUTUBE_CHANNEL_ID"] = "UC_RIGHT"
        self.order_clip("UC_RIGHT", source_hash, export_hash, export)
        with self.assertRaisesRegex(RuntimeError, "response lost"):
            self.upload(FakeYouTube(error=RuntimeError("response lost")), export)
        self.assertEqual(CP.get_order("UC_RIGHT", source_hash, export_hash)["state"], "uncertain")

    def test_clip_completion_durability_failure_requires_reconciliation(self):
        _source, source_hash, export, export_hash = self.clip_fixture()
        os.environ["YOUTUBE_CHANNEL_ID"] = "UC_RIGHT"
        self.order_clip("UC_RIGHT", source_hash, export_hash, export)
        durable_save = CP._save
        saves = []

        def fail_second_save(path, state):
            saves.append(path)
            if len(saves) == 2:
                raise CP.PublicationError("planted completion fsync")
            return durable_save(path, state)

        service = FakeYouTube()
        with mock.patch.object(CP, "_save", side_effect=fail_second_save):
            with self.assertRaisesRegex(RuntimeError, "UPLOADED BUT PUBLICATION PROOF NOT DURABLE"):
                self.upload(service, export)
        self.assertEqual(service.inserts, 1)
        self.assertEqual(outbox.outbox_state(outbox.publish_key(str(export))), "shipped")
        order = CP.get_order("UC_RIGHT", source_hash, export_hash)
        self.assertEqual(order["state"], "intent")
        self.assertTrue(order["claim_token"])
        retry = FakeYouTube()
        with self.assertRaisesRegex(RuntimeError, "DOUBLE-PUBLISH REFUSED"):
            self.upload(retry, export)
        self.assertEqual(retry.inserts, 0)

    def test_clip_shipped_receipt_failure_marks_order_uncertain(self):
        _source, source_hash, export, export_hash = self.clip_fixture()
        os.environ["YOUTUBE_CHANNEL_ID"] = "UC_RIGHT"
        self.order_clip("UC_RIGHT", source_hash, export_hash, export)
        durable_note = outbox.outbox_note

        def note(key, state, **kwargs):
            return durable_note(key, state, **kwargs) if state == "intent" else False

        service = FakeYouTube()
        with mock.patch.object(outbox, "outbox_note", side_effect=note):
            with self.assertRaisesRegex(RuntimeError, "PUBLISH INTENT NOT DURABLE"):
                self.upload(service, export)
        self.assertEqual(service.inserts, 1)
        self.assertEqual(CP.get_order("UC_RIGHT", source_hash, export_hash)["state"], "uncertain")

    def test_clip_claim_is_released_when_outbox_intent_is_not_durable(self):
        _source, source_hash, export, export_hash = self.clip_fixture()
        os.environ["YOUTUBE_CHANNEL_ID"] = "UC_RIGHT"
        self.order_clip("UC_RIGHT", source_hash, export_hash, export)
        service = FakeYouTube()
        with mock.patch.object(outbox, "append_jsonl", return_value=False):
            with self.assertRaisesRegex(RuntimeError, "PUBLISH INTENT NOT DURABLE"):
                self.upload(service, export)
        self.assertEqual(service.inserts, 0)
        order = CP.get_order("UC_RIGHT", source_hash, export_hash)
        self.assertEqual(order["state"], "intent")
        self.assertEqual(order["attempts"], 1)
        self.assertTrue(order["next_try"])


class ShipDueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tree = ast.parse((ROOT / "main.py").read_text(encoding="utf-8"))
        function = next(node for node in tree.body
                        if isinstance(node, ast.FunctionDef) and node.name == "_ship_due")
        namespace = {}
        exec(compile(ast.Module(body=[function], type_ignores=[]), "main.py", "exec"),
             namespace)
        cls.due = staticmethod(namespace["_ship_due"])

    def test_immediate_order_still_honors_retry_backoff(self):
        now = dt.datetime.now().astimezone()
        self.assertFalse(self.due({"next_try": (now + dt.timedelta(hours=1)).isoformat()}))
        self.assertTrue(self.due({"next_try": (now - dt.timedelta(seconds=1)).isoformat()}))

    def test_attempt_limit_and_invalid_counters_refuse(self):
        self.assertFalse(self.due({"attempts": 3, "max_attempts": 3}))
        self.assertFalse(self.due({"attempts": 4, "max_attempts": 3}))
        self.assertFalse(self.due({"attempts": "3", "max_attempts": 3}))
        self.assertFalse(self.due({"attempts": 0, "max_attempts": 0}))
        self.assertTrue(self.due({"attempts": 2, "max_attempts": 3}))

    def test_malformed_times_wait_instead_of_firing(self):
        self.assertFalse(self.due({"next_try": "not-a-time"}))
        self.assertFalse(self.due({"publish_at": "not-a-time"}))
        self.assertFalse(self.due(None))

    def test_schedule_and_retry_must_both_be_due(self):
        now = dt.datetime.now().astimezone()
        self.assertFalse(self.due({"publish_at": (now + dt.timedelta(hours=1)).isoformat(),
                                   "next_try": (now - dt.timedelta(seconds=1)).isoformat()}))
        self.assertTrue(self.due({"publish_at": (now - dt.timedelta(hours=1)).isoformat(),
                                  "next_try": (now - dt.timedelta(seconds=1)).isoformat()}))


class AppendDurabilityTests(SandboxCase):
    def test_planted_append_fsync_failure_returns_false(self):
        path = self.root / "append.jsonl"
        with mock.patch.object(safe_state.os, "fsync",
                               side_effect=OSError("planted append fsync")):
            self.assertFalse(safe_state.append_jsonl(str(path), {"v": 1}))
        self.assertTrue(path.exists())

    def test_planted_trim_fsync_failure_returns_false(self):
        path = self.root / "trim.jsonl"
        self.assertTrue(safe_state.append_jsonl(str(path), {"v": 1, "row": 1}, bound=1))
        with mock.patch.object(safe_state.os, "fsync",
                               side_effect=[None, OSError("planted trim fsync")]) as fsync:
            self.assertFalse(safe_state.append_jsonl(str(path), {"v": 1, "row": 2}, bound=1))
        self.assertEqual(fsync.call_count, 2)
        self.assertTrue(all(isinstance(json.loads(line), dict)
                            for line in path.read_text().splitlines()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
