import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

if os.environ.get("JOJO_TEST") == "1" and os.environ.get("JOJO_MEDIA_TESTS") != "1":
    print("SKIP-media: preview and export tests require JOJO_MEDIA_TESTS=1")
    raise SystemExit(3)

from PySide6 import QtCore, QtTest, QtWidgets
from shiboken6 import delete as delete_qt

import clip_engine as E
from clip_page import ClipsPage


class Controller:
    def __init__(self):
        self.worker = None
        self.clips_busy = False


def ffmpeg(*args):
    return subprocess.run(
        [shutil.which("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *map(str, args)],
        capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


class ClipPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        cls.media = tempfile.TemporaryDirectory(prefix="jojo-clips-ui-media-")
        cls.source = Path(cls.media.name) / "synthetic.mp4"
        result = ffmpeg(
            "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=10",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
            "-t", "8", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k", "-shortest", cls.source,
        )
        if result.returncode:
            raise RuntimeError(result.stderr.decode("utf-8", "replace"))

    @classmethod
    def tearDownClass(cls):
        cls.media.cleanup()

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="jojo-clips-ui-state-")
        self.old_state = os.environ.get("JOJO_STATE_DIR")
        os.environ["JOJO_STATE_DIR"] = self.temporary.name
        os.environ["JOJO_TEST"] = "1"
        self.controller = Controller()
        self.page = ClipsPage(self.controller)
        self.page.resize(1280, 800)
        self.page.show()
        QtTest.QTest.qWait(20)

    def tearDown(self):
        if self.page.is_busy():
            self.page._cancel()
            self.page.process.kill()
            self.page.process.waitForFinished(3000)
        self.page.prepare_close()
        self.page.player.stop()
        self.page.player.setSource(QtCore.QUrl())
        self.page.close()
        delete_qt(self.page)
        self.app.processEvents()
        if self.old_state is None:
            os.environ.pop("JOJO_STATE_DIR", None)
        else:
            os.environ["JOJO_STATE_DIR"] = self.old_state
        self.temporary.cleanup()

    def imported(self):
        result = E.dispatch("import", {"source": str(self.source), "rights": {
            "basis": "owned", "note": "Synthetic media created for this isolated test",
        }})
        return result.project, result.project_path

    def run_job(self, trigger):
        trigger()
        self.assertIsNotNone(self.page.process, self.page.status.text())
        deadline = time.monotonic() + 45
        while self.page.is_busy() and time.monotonic() < deadline:
            QtTest.QTest.qWait(20)
        self.assertFalse(self.page.is_busy(), "Clipping job did not finish")
        self.app.processEvents()
        result = json.loads((self.page.job_path.parent / "result.json").read_text(encoding="utf-8"))
        self.assertTrue(result["ok"], result.get("error"))
        self.assertFalse(self.controller.clips_busy)
        return result

    def finish_cut(self, title, start, end):
        self.page.title.setText(title)
        self.page.start.setValue(start)
        self.page.end.setValue(end)
        self.page.caption_table.setRowCount(0)
        self.page._add_caption()
        self.page.caption_table.item(0, 2).setText("Corrected synthetic caption")
        self.page.export_approval.setChecked(True)
        self.assertTrue(self.page._save_edit(), self.page.status.text())

    def test_offscreen_import_suggest_edit_preview_export_batch_and_resume(self):
        self.assertFalse(self.page.preview_btn.isEnabled())
        self.page._import_source()
        self.assertIn("Choose a local video file first", self.page.status.text())
        self.assertIsNone(self.page.process)

        self.page.source_input.setText(str(self.source))
        self.page._import_source()
        self.assertIn("Confirm your rights", self.page.status.text())
        self.assertIsNone(self.page.process)
        self.page.rights_note.setText("Synthetic owner record for UI test")
        self.page.rights_confirm.setChecked(True)
        imported = self.run_job(self.page._import_source)
        self.assertTrue(Path(imported["project_path"]).is_file())
        self.assertTrue(self.page.transcribe_btn.isEnabled())
        self.assertIn("Source imported", self.page.status.text())

        project = E.load_project(imported["project_path"])
        project["transcript"] = {"language": "en", "model": "tiny", "segments": [
            {"start": 0.0, "end": 2.5, "text": "First we set the camera on a tripod.",
             "words": [{"start": 0.0, "end": 2.5, "word": "First we set the camera on a tripod."}]},
            {"start": 2.5, "end": 5.0, "text": "Then we place the subject beside the window.",
             "words": [{"start": 2.5, "end": 5.0, "word": "Then we place the subject beside the window."}]},
            {"start": 5.0, "end": 8.0, "text": "Finally we check the exposure before recording.",
             "words": [{"start": 5.0, "end": 8.0, "word": "Finally we check the exposure before recording."}]},
        ]}
        self.page._set_project(project, E.save_project(project))
        self.assertTrue(self.page.suggest_btn.isEnabled())
        self.page.min_length.setValue(3)
        self.page.max_length.setValue(6)
        self.page.count.setValue(2)
        suggested = self.run_job(self.page._suggest)
        self.assertGreaterEqual(len(suggested["project"]["candidates"]), 1)
        self.assertEqual(self.page.tabs.currentWidget(), self.page.moments_tab)

        self.page.candidates.setCurrentRow(0)
        self.finish_cut("First synthetic cut", 0.5, 3.5)
        preview = self.run_job(self.page._render_preview)
        self.assertTrue(self.page._preview_path)
        self.assertTrue(Path(self.page._preview_path).is_file())
        self.assertIn("Rendered edit", self.page.preview_label.text())
        self.assertEqual(len([p for p in preview["outputs"] if p.lower().endswith(".mp4")]), 1)

        exported = self.run_job(self.page._export)
        self.assertTrue(any(p.lower().endswith(".mp4") for p in exported["outputs"]))
        self.assertIn("Nothing published", self.page.status.text())
        self.assertEqual(self.page.outputs.count(), 1,
                         f"outputs={exported['outputs']} exports={exported['project'].get('exports')}")

        # An auto-clip job name is not a render receipt status; verify it as an export.
        auto_project = copy.deepcopy(exported["project"])
        auto_project["pipeline"] = {
            "v": 2, "run_id": "a" * 32, "state": "complete", "min_seconds": 3.0, "max_seconds": 60.0,
            "requested_count": 1, "completed_count": 1, "stages": [],
            "proof_path": str(E.state_root() / "proof" / "auto.json"),
            "outputs": list(exported["outputs"]),
            "publication": {"requested": False, "approved": False, "destinations": [],
                            "results": [], "reason": "Local auto-clip run; publication was not requested"}}
        (self.page.job_path.parent / "result.json").write_text(json.dumps({
            "ok": True, "project": auto_project, "project_path": exported["project_path"],
            "outputs": list(exported["outputs"]), "error": ""}), encoding="utf-8")
        self.page.process = type("FinishedProcess", (), {
            "readAllStandardOutput": lambda self: b"", "readAllStandardError": lambda self: b"",
            "deleteLater": lambda self: None, "state": lambda self: 0,
            "NotRunning": 0})()
        self.page._job_action = "auto_clip"
        self.page._job_finished(0, QtCore.QProcess.NormalExit)
        self.assertIn("exported locally and technically checked", self.page.status.text())
        self.assertNotIn("Unknown render action", self.page.status.text())
        self.assertEqual(self.page.tabs.currentWidget(), self.page.moments_tab)

        self.page._show_source()
        self.page.player.setPosition(4000)
        self.page._add_manual()
        manual_index = self.page.candidates.count() - 1
        self.finish_cut("Second synthetic cut", 4.0, 7.0)
        self.page.candidates.item(0).setCheckState(QtCore.Qt.Checked)
        self.page.candidates.item(manual_index).setCheckState(QtCore.Qt.Checked)
        batch = self.run_job(self.page._export_batch)
        self.assertEqual(len([p for p in batch["outputs"] if p.lower().endswith(".mp4")]), 2)
        self.assertIn("2 local short(s)", self.page.status.text())

        resumed = ClipsPage(self.controller)
        resumed._set_project(E.load_project(batch["project_path"]), batch["project_path"])
        self.assertEqual(resumed.candidates.count(), len(batch["project"]["candidates"]))
        self.assertEqual(resumed.outputs.count(), len(batch["project"]["exports"]))
        self.assertTrue(resumed.prepare_close())
        resumed.player.stop()
        resumed.player.setSource(QtCore.QUrl())
        resumed.close()
        delete_qt(resumed)
        self.app.processEvents()

    def test_batch_refuses_unapproved_checked_cut(self):
        project, path = self.imported()
        project["candidates"] = [{"id": "one", "title": "One", "start": 0.5, "end": 3.5,
                                  "manual": True, "reason": "Manual"}]
        project["edits"] = {"one": {"selected": True, "start": 0.5, "end": 3.5,
                                    "title": "One", "layout": "portrait-fit",
                                    "captions": False, "approved": False}}
        self.page._set_project(project, E.save_project(project))
        self.page.candidates.setCurrentRow(0)
        self.page._export_batch()
        self.assertIn("approve every checked cut", self.page.status.text())
        self.assertIsNone(self.page.process)

    def test_success_receipt_without_video_and_invalid_project_are_failures(self):
        project, path = self.imported()
        project["candidates"] = [{"id": "one", "title": "One", "start": 0.5, "end": 3.5,
                                  "manual": True, "reason": "Manual"}]
        path = E.save_project(project)
        self.page._set_project(project, path)
        self.page.candidates.setCurrentRow(0)
        self.page.title.setText("One")
        self.page.captions_on.setChecked(False)
        with patch.object(E, "create_job", wraps=E.create_job), \
                patch.object(QtCore.QProcess, "start"):
            self.page._render_preview()
            self.assertIsNotNone(self.page.process)
            result_path = self.page.job_path.parent / "result.json"
            result_path.write_text(json.dumps({"ok": True, "project": project,
                "project_path": path, "outputs": [], "error": ""}), encoding="utf-8")
            self.page._job_finished(0, QtCore.QProcess.NormalExit)
            self.assertIn("no finished video", self.page.status.text())
            self.assertEqual(self.page.progress.value(), 0)

            self.page._render_preview()
            result_path = self.page.job_path.parent / "result.json"
            result_path.write_text(json.dumps({"ok": True, "project": {"v": 999},
                "project_path": path, "outputs": [], "error": ""}), encoding="utf-8")
            self.page._job_finished(0, QtCore.QProcess.NormalExit)
            self.assertIn("No valid completed job receipt", self.page.status.text())
            self.assertEqual(self.page.progress.value(), 0)

    def test_cancel_and_close_are_cooperative_and_generation_stays_blocked(self):
        project, path = self.imported()
        self.page._set_project(project, path)
        with patch.object(E, "create_job", wraps=E.create_job), \
                patch.object(QtCore.QProcess, "start"):
            self.page._transcribe()
            self.assertTrue(self.controller.clips_busy)
            with patch.object(self.page, "is_busy", return_value=True):
                self.page._cancel()
                self.assertTrue((self.page.job_path.parent / "cancel").is_file())
                self.assertFalse(self.page.cancel_btn.isEnabled())
                self.assertFalse(self.page.prepare_close())
                self.assertIn("Close the window again", self.page.status.text())
        self.page.process = None
        self.controller.clips_busy = False


class ClipPageHardeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="jojo-clips-ui-hardening-")
        self.old_state = os.environ.get("JOJO_STATE_DIR")
        self.old_test = os.environ.get("JOJO_TEST")
        os.environ["JOJO_STATE_DIR"] = self.temporary.name
        os.environ["JOJO_TEST"] = "1"
        self.controller = Controller()
        self.page = ClipsPage(self.controller)
        self.page._show_source = lambda: None
        self.page._show_render = lambda path: None
        source = Path(self.temporary.name) / "source.mp4"
        source.write_bytes(b"isolated UI fixture")
        self.project = {"v": 1, "revision": 0,
                        "id": hashlib.sha256(source.read_bytes()).hexdigest(),
                        "source": str(source), "title": "UI fixture", "url": "",
                        "duration": 8.0, "width": 320, "height": 240, "fps": 10.0,
                        "has_audio": False, "rights": {"basis": "owned", "note": "UI test record"},
                        "transcript": {}, "exports": [],
                        "candidates": [{"id": "one", "title": "One", "start": 0.5, "end": 3.5,
                                        "reason": "Manual fixture"},
                                       {"id": "two", "title": "Two", "start": 4.0, "end": 7.0,
                                        "reason": "Manual fixture"}],
                        "edits": {}}
        self.path = E.save_project(self.project)
        self.project = E.load_project(self.path)
        self.page._set_project(self.project, self.path)

    def tearDown(self):
        self.page._save_timer.stop()
        if self.page.process is not None:
            self.page.process.deleteLater()
        self.controller.clips_busy = False
        delete_qt(self.page)
        self.app.processEvents()
        if self.old_state is None:
            os.environ.pop("JOJO_STATE_DIR", None)
        else:
            os.environ["JOJO_STATE_DIR"] = self.old_state
        if self.old_test is None:
            os.environ.pop("JOJO_TEST", None)
        else:
            os.environ["JOJO_TEST"] = self.old_test
        self.temporary.cleanup()

    def test_failed_edit_save_keeps_the_saved_project_unchanged(self):
        self.page.title.setText("Uncommitted title")
        self.page.captions_on.setChecked(False)
        with patch.object(E, "save_project", side_effect=E.ClipError("planted save conflict")):
            self.assertFalse(self.page._save_edit())
        self.assertEqual(self.page.project["edits"], {})
        self.assertEqual(E.load_project(self.path)["edits"], {})
        self.assertIn("planted save conflict", self.page.status.text())

    def test_failed_switch_restores_the_previous_candidate_row(self):
        self.page.title.clear()
        self.page.captions_on.setChecked(False)
        self.page.candidates.setCurrentRow(1)
        self.assertEqual(self.page.candidate_id, "one")
        self.assertEqual(self.page.candidates.currentRow(), 0)
        self.assertIn("Edit not saved", self.page.status.text())

    def test_cached_small_model_is_default_for_transcription_and_auto_clip(self):
        self.assertEqual(self.page.model.currentData(), "small")
        with patch.object(self.page, "_start_job") as start:
            self.page._transcribe()
            self.assertEqual(start.call_args.args[0], "transcribe")
            self.assertEqual(start.call_args.args[1]["model"], "small")

            self.page.link_input.setText("https://example.com/video")
            self.page.rights_note.setText("Synthetic UI test permission")
            self.page.rights_confirm.setChecked(True)
            self.page._auto_link()
            self.assertEqual(start.call_args.args[0], "auto_clip")
            self.assertEqual(start.call_args.args[1]["model"], "small")
            self.assertFalse(start.call_args.args[1]["publish"])

    def test_starting_a_job_disables_every_editor_mutation_control(self):
        self.page.captions_on.setChecked(False)
        with patch.object(E, "create_job", wraps=E.create_job), patch.object(QtCore.QProcess, "start"):
            self.page._suggest()
        self.assertTrue(self.controller.clips_busy)
        self.assertTrue(all(not control.isEnabled() for control in self.page._mutation_controls))
        with patch.object(self.page, "is_busy", return_value=True):
            self.assertFalse(self.page._save_edit())

    def test_failed_job_reloads_newer_saved_project_state(self):
        current = E.load_project(self.path)
        current["title"] = "Saved by another window"
        E.save_project(current)
        job = Path(self.temporary.name) / "job.json"
        job.write_text("{}", encoding="utf-8")
        (job.parent / "result.json").write_text(json.dumps({
            "ok": False, "project": self.project, "project_path": self.path,
            "outputs": [], "error": "Planted batch failure"}), encoding="utf-8")
        process = type("FinishedProcess", (), {
            "readAllStandardOutput": lambda self: b"", "readAllStandardError": lambda self: b"",
            "deleteLater": lambda self: None})()
        self.page.process = process
        self.page.job_path = job
        self.page._job_action = "export_batch"
        self.page._job_finished(1, QtCore.QProcess.CrashExit)
        self.assertEqual(self.page.project["title"], "Saved by another window")
        self.assertIn("Planted batch failure", self.page.status.text())


if __name__ == "__main__":
    unittest.main(verbosity=2)
