import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import clip_engine as E


class ClipLinkBackendTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="jojo-clip-link-")
        self.old_state = os.environ.get("JOJO_STATE_DIR")
        os.environ["JOJO_STATE_DIR"] = self.temporary.name
        os.environ["JOJO_TEST"] = "1"

    def tearDown(self):
        if self.old_state is None:
            os.environ.pop("JOJO_STATE_DIR", None)
        else:
            os.environ["JOJO_STATE_DIR"] = self.old_state
        self.temporary.cleanup()

    def test_only_an_installed_local_runtime_is_enabled(self):
        with mock.patch.object(E.shutil, "which", side_effect=lambda name: {
                "node": "C:/local/node.exe", "deno": "C:/local/deno.exe"}.get(name)):
            self.assertEqual(E.installed_js_runtimes(), {"node": {"path": "C:/local/node.exe"}})
        with mock.patch.object(E.shutil, "which", side_effect=lambda name: {
                "deno": "C:/local/deno.exe"}.get(name)):
            self.assertEqual(E.installed_js_runtimes(), {"deno": {"path": "C:/local/deno.exe"}})
        with mock.patch.object(E.shutil, "which", return_value=None):
            self.assertEqual(E.installed_js_runtimes(), {})

    def test_downloader_enables_local_javascript_without_remote_code(self):
        import yt_dlp
        captured = {}

        class StopBeforeNetwork(Exception):
            pass

        class FakeDownloader:
            def __init__(self, options):
                captured.update(options)
                raise StopBeforeNetwork

        folder = Path(self.temporary.name) / "download"
        folder.mkdir()
        with mock.patch.object(E, "safe_public_url", return_value="https://example.com/video"), \
                mock.patch.object(E, "require_space"), \
                mock.patch.object(E, "installed_js_runtimes", return_value={"node": {"path": "local-node"}}), \
                mock.patch.object(yt_dlp, "YoutubeDL", FakeDownloader):
            with self.assertRaises(StopBeforeNetwork):
                E.download_source("https://example.com/video", folder, E.Context())
        self.assertEqual(captured["js_runtimes"], {"node": {"path": "local-node"}})
        self.assertEqual(captured["format"],
                         "bestvideo[height<=480][vcodec^=avc1]+bestaudio[acodec^=mp4a]/"
                         "bestvideo[height<=480][vcodec^=avc1]/best[height<=480]/"
                         "bestvideo[height<=480]+bestaudio/best[height<=480]")
        self.assertNotIn("1080", captured["format"])
        self.assertEqual(captured["remote_components"], [])
        self.assertEqual(captured["plugin_dirs"], [])
        self.assertEqual(captured["http_headers"]["Accept-Encoding"], "identity")
        self.assertIsNone(captured["cookiefile"])
        self.assertIsNone(captured["cookiesfrombrowser"])
        self.assertIsNone(captured["external_downloader"])
        self.assertTrue(captured["noplaylist"])
        self.assertEqual(captured["playlist_items"], "1")

    def test_stream_limit_is_checked_before_any_download(self):
        import yt_dlp
        for height in (481, 600, 720, None, True, "480"):
            downloaded = []

            class FakeDownloader:
                def __init__(self, options):
                    self.params = options

                def __enter__(self):
                    return self

                def __exit__(self, *unused):
                    return False

                def urlopen(self, request):
                    raise AssertionError("No network is permitted")

                def extract_info(self, url, download=False):
                    return {"duration": 20, "height": 480, "requested_formats": [
                        {"vcodec": "none", "protocol": "https", "url": "https://example.com/audio"},
                        {"vcodec": "avc1", "height": height, "protocol": "https",
                         "url": "https://example.com/video"}]}

                def process_info(self, info):
                    downloaded.append(info)
                    raise AssertionError("An unsafe selection must not start even its audio download")

            with self.subTest(height=height), \
                    mock.patch.object(E, "safe_public_url", side_effect=lambda url: url), \
                    mock.patch.object(E, "require_space"), \
                    mock.patch.object(E, "configure_downloader_transport"), \
                    mock.patch.object(yt_dlp, "YoutubeDL", FakeDownloader):
                with self.assertRaisesRegex(E.ClipError, "480p"):
                    E.download_source("https://example.com/video", Path(self.temporary.name), E.Context())
                self.assertFalse(downloaded)

    def test_extractor_failure_is_an_actionable_clip_error(self):
        import yt_dlp

        class FakeDownloader:
            def __init__(self, options):
                self.options = options

            def __enter__(self):
                return self

            def __exit__(self, *unused):
                return False

            def urlopen(self, request):
                raise AssertionError("No request may leave this test")

            def extract_info(self, url, download=False):
                raise RuntimeError("Sign in to confirm your age")

        folder = Path(self.temporary.name) / "download"
        folder.mkdir()
        with mock.patch.object(E, "safe_public_url", return_value="https://example.com/video"), \
                mock.patch.object(E, "require_space"), \
                mock.patch.object(E, "installed_js_runtimes", return_value={}), \
                mock.patch.object(E, "configure_downloader_transport"), \
                mock.patch.object(yt_dlp, "YoutubeDL", FakeDownloader):
            with self.assertRaisesRegex(E.ClipError, "require a login") as caught:
                E.download_source("https://example.com/video", folder, E.Context())
        self.assertIn("Sign in to confirm your age", str(caught.exception))

    def test_redirect_is_validated_before_the_original_handler_runs(self):
        calls = []
        ctx = E.Context()

        def original(request, response, code, message, headers, new_url):
            calls.append("original")
            return "redirected"

        def checked(url):
            calls.append(("checked", url))

        with mock.patch.object(E, "safe_public_url", side_effect=checked):
            result = E._checked_redirect(original, ctx, "request", "response", 302,
                                         "Found", {}, "https://example.com/video")
        self.assertEqual(result, "redirected")
        self.assertEqual(calls, [("checked", "https://example.com/video"), "original"])

    def test_rights_are_checked_before_any_link_fetch(self):
        with mock.patch.object(E, "download_source") as download:
            with self.assertRaisesRegex(E.ClipError, "rights note"):
                E.import_source({"source": "https://example.com/video", "rights": {
                    "basis": "owned", "note": ""}}, E.Context())
        download.assert_not_called()

    def test_public_link_import_feeds_the_normal_project_without_rendering(self):
        url = "https://www.youtube.com/watch?v=offline-fixture"

        def fake_download(permitted_url, folder, ctx):
            self.assertEqual(permitted_url, url)
            source = folder / "source.mp4"
            source.write_bytes(b"offline source fixture")
            return source, "Offline fixture"

        metadata = {"duration": 12.0, "width": 640, "height": 360,
                    "fps": 30.0, "has_audio": True}
        with mock.patch.object(E, "safe_public_url", return_value=url), \
                mock.patch.object(E, "download_source", side_effect=fake_download), \
                mock.patch.object(E, "hash_source", return_value="a" * 64), \
                mock.patch.object(E, "probe", return_value=metadata):
            ctx = E.Context()
            E.import_source({"source": url, "rights": {
                "basis": "licensed", "note": "Offline permission fixture"}}, ctx)
        project = E.load_project(ctx.project_path)
        self.assertEqual(project["url"], url)
        self.assertEqual(project["title"], "Offline fixture")
        self.assertEqual(project["rights"]["basis"], "licensed")
        self.assertTrue(project["download_checks"]["request_urls_checked"])


class DestinationLabelTests(unittest.TestCase):
    def test_published_rows_carry_the_platform_id_and_other_rows_carry_the_blocker(self):
        from clip_page import _destination_label
        published = _destination_label({"destination": "youtube", "status": "published",
                                        "platform_id": "yt-offline-1", "reason": ""})
        self.assertIn("youtube published", published)
        self.assertIn("yt-offline-1", published)
        stuck = _destination_label({"destination": "youtube", "status": "uncertain",
                                    "platform_id": "", "reason": "Reconcile the prior attempt"})
        self.assertIn("uncertain", stuck)
        self.assertIn("Reconcile the prior attempt", stuck)


class ClipLinkPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6 import QtWidgets
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        cls.QtWidgets = QtWidgets

    def setUp(self):
        from clip_page import ClipsPage
        self.temporary = tempfile.TemporaryDirectory(prefix="jojo-clip-link-page-")
        self.old_state = os.environ.get("JOJO_STATE_DIR")
        os.environ["JOJO_STATE_DIR"] = self.temporary.name
        os.environ["JOJO_TEST"] = "1"
        self.page = ClipsPage(object())
        self.page._show_source = lambda: None
        self.page._show_render = lambda path: None

    def tearDown(self):
        self.page._save_timer.stop()
        self.page.player.stop()
        self.page.close()
        self.page.deleteLater()
        self.app.processEvents()
        if self.old_state is None:
            os.environ.pop("JOJO_STATE_DIR", None)
        else:
            os.environ["JOJO_STATE_DIR"] = self.old_state
        self.temporary.cleanup()

    def saved_project(self, url):
        import hashlib
        source = Path(self.temporary.name) / "saved-source.mp4"
        source.write_bytes(b"saved link fixture bytes")
        project = {"v": 1, "revision": 0, "id": hashlib.sha256(source.read_bytes()).hexdigest(),
                   "source": str(source), "title": "Saved link fixture", "url": url,
                   "duration": 8.0, "width": 320, "height": 240, "fps": 10.0, "has_audio": False,
                   "rights": {"basis": "licensed", "note": "Licence 42"},
                   "transcript": {}, "candidates": [], "edits": {}, "exports": []}
        return project, E.save_project(project)

    def test_a_saved_link_is_loaded_and_never_fetched_again(self):
        url = "https://www.youtube.com/watch?v=savedfixture"
        project, path = self.saved_project(url)
        self.page.link_input.setText(url)
        with mock.patch.object(self.page, "_start_job") as start:
            self.page._import_link()
        start.assert_not_called()
        self.assertEqual(self.page.project_path, path)
        self.assertEqual(self.page.project["id"], project["id"])
        self.assertEqual(self.page.rights_basis.currentData(), "licensed")
        self.assertEqual(self.page.rights_note.text(), "Licence 42")
        self.assertIn("already saved", self.page.status.text())
        self.assertFalse(self.page.rights_confirm.isChecked())
        self.page.rights_confirm.setChecked(True)
        with mock.patch.object(self.page, "_start_job") as start:
            self.page._auto_link()
        self.assertEqual(start.call_args.args[0], "auto_clip")
        self.assertEqual(start.call_args.args[1]["project_path"], path)
        self.assertNotIn("source", start.call_args.args[1])

    def test_a_rights_conflict_asks_the_owner_and_reruns_with_the_decision(self):
        message = (f"{E.RIGHTS_CONFLICT}: this source is already recorded as 'owned' (permission) "
                   "and you asked for 'licensed'. Choose rights_decision=keep_saved to run with the "
                   "saved record, or rights_decision=update_saved to replace it")
        self.page._job_action = "import"
        self.page._job_params = {"source": "https://example.com/v", "rights": {"basis": "licensed", "note": "L"}}
        for label, decision in (("Keep the saved record", "keep_saved"),
                                ("Replace it with my record", "update_saved"),
                                ("Cancel", None)):
            with mock.patch.object(self.page, "_start_job") as start:
                def click(box, wanted=label):
                    button = next(item for item in box.buttons() if item.text() == wanted)
                    button.click()
                    return 0
                with mock.patch.object(self.QtWidgets.QMessageBox, "exec", click):
                    self.page._rights_decision(message)
            if decision is None:
                start.assert_not_called()
            else:
                self.assertEqual(start.call_args.args[0], "import")
                params = start.call_args.args[1]
                self.assertEqual(params["rights_decision"], decision)
                self.assertEqual(params["source"], "https://example.com/v")
                self.assertEqual(params["rights"], {"basis": "licensed", "note": "L"})

    def candidate_project(self, url):
        project, path = self.saved_project(url)
        project["candidates"] = [{"id": "c" * 32, "title": "Untitled cut", "start": 0.0, "end": 6.0,
                                  "manual": True, "reason": "Manual selection — review the full thought."}]
        return project, E.save_project(project)

    def test_a_candidate_without_caption_text_cannot_keep_captions_enabled(self):
        project, path = self.candidate_project("https://www.youtube.com/watch?v=captionfixture")
        self.page._set_project(E.load_project(path), path)
        self.assertEqual(self.page.candidate_id, "c" * 32)
        self.assertFalse(self.page.captions_on.isChecked())
        self.assertFalse(self.page.captions_on.isEnabled())
        self.assertTrue(self.page._save_edit())
        saved = E.load_project(self.page.project_path)
        self.assertFalse(saved["edits"]["c" * 32]["captions"])
        self.assertTrue(self.page.prepare_close())

    def test_a_rejected_edit_save_never_traps_the_window(self):
        project, path = self.candidate_project("https://www.youtube.com/watch?v=closefixture")
        self.page._set_project(E.load_project(path), path)
        with mock.patch.object(E, "save_project", side_effect=E.ClipError("fixture rejection")):
            self.assertFalse(self.page._save_edit())
            self.assertTrue(self.page.prepare_close())

    def test_pasted_links_have_a_prominent_fetch_action_and_keep_rights_gate(self):
        self.page.rights_note.setText("Owner permission fixture")
        self.page.rights_confirm.setChecked(True)
        urls = (
            "https://www.youtube.com/watch?v=fixture",
            "https://www.instagram.com/reel/fixture/",
            "https://www.facebook.com/watch/?v=fixture",
            "https://x.com/example/status/1",
        )
        with mock.patch.object(self.page, "_start_job") as start:
            for url in urls:
                self.page.link_input.setText(url)
                self.page._import_link()
                self.assertEqual(start.call_args.args[0], "import")
                self.assertEqual(start.call_args.args[1]["source"], url)
            self.page.rights_confirm.setChecked(False)
            self.page._import_link()
            self.assertEqual(start.call_count, len(urls))
        self.assertEqual(self.page.link_btn.text(), "Fetch video")
        self.assertTrue(any("YouTube" in label.text()
                            for label in self.page.source_tab.findChildren(self.QtWidgets.QLabel)))
        self.assertIn("confirm your rights", self.page.status.text().casefold())

    def test_auto_clip_keeps_the_rights_gate_and_defaults_to_local(self):
        self.page.rights_note.setText("Owner permission fixture")
        self.page.rights_confirm.setChecked(True)
        self.page.link_input.setText("https://www.youtube.com/watch?v=fixture")
        with mock.patch.object(self.page, "_start_job") as start:
            self.page.auto_count.setValue(3)
            self.page._auto_link()
            params = start.call_args.args[1]
            self.assertEqual(start.call_args.args[0], "auto_clip")
            self.assertEqual((params["min_seconds"], params["max_seconds"]), (3, 60))
            self.assertEqual(params["count"], 3)
            self.assertEqual(params["font_size"], 48)
            self.assertNotIn("target_seconds", params)
            self.assertIn("complete event", self.page.auto_btn.text())
            self.assertIs(params["publish"], False)
            self.page.rights_confirm.setChecked(False)
            self.page._auto_link()
            self.assertEqual(start.call_count, 1)
        self.assertIn("confirm your rights", self.page.status.text().casefold())

    def test_publish_option_needs_the_exact_channel_and_the_loaded_source(self):
        self.page.rights_note.setText("Owner permission fixture")
        self.page.rights_confirm.setChecked(True)
        self.page.link_input.setText("https://www.youtube.com/watch?v=fixture")
        self.page.project = {"id": "a" * 64, "url": "https://www.youtube.com/watch?v=fixture",
                             "source": "C:/fixture/source.mp4"}
        self.page.project_path = "C:/fixture/projects/" + "a" * 64 + ".json"
        self.page.publish_check.setChecked(True)
        with mock.patch.object(self.page, "_start_job") as start:
            self.page._auto_link()
            self.assertEqual(start.call_count, 0)
            self.assertIn("channel id", self.page.status.text().casefold())
            self.page.channel_input.setText("UC" + "X" * 22)
            self.page._auto_link()
            params = start.call_args.args[1]
        self.assertIs(params["publish"], True)
        self.assertEqual(params["destinations"], ["youtube"])
        self.assertEqual(params["youtube_channel_id"], "UC" + "X" * 22)
        self.assertEqual(params["project_path"], self.page.project_path)
        policy = params["publication_policy"]
        self.assertIs(policy["authorized"], True)
        self.assertEqual(policy["scope"], "publish_auto_clips")
        self.assertEqual(policy["source_sha256"], "a" * 64)
        self.assertEqual(policy["channel_id"], "UC" + "X" * 22)
        self.assertTrue(policy["actor"])
        self.assertTrue(policy["authorized_at"])

    def test_upload_proof_reads_the_durable_ledger_and_never_uploads(self):
        export = "C:/fixture/exports/clip.mp4"
        self.page.channel_input.setText("UC" + "Q" * 22)
        self.page.project = {"exports": [{"status": "exported", "files": [
            export, "C:/fixture/exports/clip.srt", "C:/fixture/exports/clip.json"]}]}
        proof = {"destination": "youtube", "status": "published", "platform_id": "yt-1", "reason": ""}
        with mock.patch("clip_publisher.status", return_value=proof) as read:
            self.page._publication_proof()
        read.assert_called_once_with(export, "UC" + "Q" * 22)
        self.assertIn("published yt-1", self.page.status.text())
        missing = {"destination": "youtube", "status": "unrecorded", "platform_id": "", "reason": ""}
        with mock.patch("clip_publisher.status", return_value=missing):
            self.page._publication_proof()
        self.assertIn("unrecorded", self.page.status.text())
        self.page.channel_input.setText("")
        with mock.patch("clip_publisher.status") as read:
            self.page._publication_proof()
        read.assert_not_called()
        self.assertIn("channel id", self.page.status.text().casefold())

    def test_local_run_without_publish_is_unchanged(self):
        self.page.rights_note.setText("Owner permission fixture")
        self.page.rights_confirm.setChecked(True)
        self.page.link_input.setText("https://www.youtube.com/watch?v=fixture")
        self.page.project = {"id": "b" * 64}
        self.page.publish_check.setChecked(False)
        with mock.patch.object(self.page, "_start_job") as start:
            self.page._auto_link()
        params = start.call_args.args[1]
        self.assertIs(params["publish"], False)
        self.assertEqual(params["destinations"], [])
        self.assertNotIn("publication_policy", params)
        self.assertNotIn("project_path", params)

    def test_resume_reuses_saved_project_and_crash_is_not_reported_success(self):
        self.page.project_path = "C:/fixture/project.json"
        with mock.patch.object(self.page, "_start_job") as start:
            self.page._resume_auto()
            self.assertEqual(start.call_args.args[1]["project_path"], self.page.project_path)
            self.assertIs(start.call_args.args[1]["publish"], False)
        result = {"ok": True, "outputs": [], "project": {"pipeline": {}}}
        with tempfile.TemporaryDirectory() as folder:
            self.page.job_path = Path(folder) / "request.json"
            (Path(folder) / "result.json").write_text(json.dumps(result), encoding="utf-8")
            self.page.process = mock.Mock()
            self.page.process.state.return_value = self.page.process.NotRunning
            self.page._read_stdout = lambda: None
            self.page._read_stderr = lambda: None
            self.page.controller = mock.Mock()
            from PySide6 import QtCore
            self.page._job_finished(1, QtCore.QProcess.CrashExit)
        self.assertIn("crashed", self.page.status.text().casefold())

    def test_readiness_and_resume_controls_keep_the_rights_gate(self):
        self.page.rights_note.setText("Owner permission fixture")
        self.page.rights_confirm.setChecked(True)
        self.page.link_input.setText("https://www.youtube.com/watch?v=fixture")
        with mock.patch.object(self.page, "_start_job") as start:
            self.page._preflight()
            self.assertEqual(start.call_args.args[0], "clip_preflight")
            self.assertEqual(start.call_args.args[1]["source"], self.page.link_input.text())
            self.page.rights_confirm.setChecked(False)
            self.page._preflight()
            self.assertEqual(start.call_count, 1)
            self.assertIn("rights", self.page.status.text().casefold())
            self.page.rights_confirm.setChecked(True)
            self.page.project_path = "C:/fixture/project.json"
            self.page._preflight()
            self.assertEqual(start.call_args.args[1]["project_path"], self.page.project_path)
            self.page._resume_auto()
            self.assertEqual(start.call_args.args[0], "auto_clip")
            self.assertEqual(start.call_args.args[1]["project_path"], self.page.project_path)

    def test_local_import_remains_a_separate_working_action(self):
        self.page.rights_note.setText("Local owner fixture")
        self.page.rights_confirm.setChecked(True)
        self.page.source_input.setText("C:/videos/local.mp4")
        with mock.patch.object(self.page, "_start_job") as start:
            self.page._import_source()
        self.assertEqual(start.call_args.args[1]["source"], "C:/videos/local.mp4")


class ClipNamingTests(unittest.TestCase):
    """A cut is unnamed only in English, and the heading names its controls.

    The list and the export door both read _needs_a_name: call a real headline
    "unnamed" and a finished clip cannot be exported, let the placeholder
    through and "Untitled cut" is published.
    """

    def test_placeholder_names(self):
        from clip_page import _needs_a_name
        for named in ["Why the swing stops moving",
                      "إطلاق أول حدث واجه هذه المشكلة",
                      "الغرفة التي لا تنام", "Последний шанс",
                      "00:07 the moment he left"]:
            self.assertFalse(_needs_a_name(named),
                             f"real headline called unnamed: {named!r}")
        for blank in ["Untitled cut", "  ", "untitled", "New Cut",
                      "Manual cut 00:07 – 00:37", "manual cut 1:02 – 1:31"]:
            self.assertTrue(_needs_a_name(blank),
                            f"placeholder slipped through: {blank!r}")

    def test_moments_heading_sits_above_its_controls(self):
        src = (ROOT / "clip_page.py").read_text(encoding="utf-8")
        body = src[src.index("def _build_moments"):src.index("def _build_finish")]
        self.assertLess(body.index('"CardTitle"'), body.index("self.min_length = "))

    def test_an_untitled_cut_cannot_leave_the_studio(self):
        src = (ROOT / "clip_page.py").read_text(encoding="utf-8")
        job = src[src.index("def _start_job"):src.index("def _process_error")]
        self.assertIn("_needs_a_name", job)
        self.assertIn('"export", "export_batch"', job)


if __name__ == "__main__":
    unittest.main(verbosity=2)
