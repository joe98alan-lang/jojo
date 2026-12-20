"""Offscreen regression proof for the Qt English voice-fallback setting.

The real app_settings.json is never opened for writing: controller_qt's
settings path is redirected to a temporary directory for every test.
"""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["JOJO_TEST"] = "1"
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from PySide6 import QtCore, QtWidgets
from shiboken6 import delete as delete_qt

import app_qt as A
import controller_qt as C
import theme as T
from app_qt import CreatePage, SettingsPage


VOICE = "English Female - Heart (offline)"


class DefaultsOnlySettingsPage(SettingsPage):
    """Build the real Defaults section without unrelated account widgets."""

    def _sec_accounts(self):
        return QtWidgets.QWidget()


class QtVoiceFallbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = A.build_app()
        # CreatePage schedules a preview warm-up. Keep it inert so this test
        # cannot produce audio, load a voice model, or start background work.
        cls.warm_preview = patch.object(CreatePage, "_warm_preview", return_value=None)
        cls.warm_preview.start()

    @classmethod
    def tearDownClass(cls):
        cls.warm_preview.stop()

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="jojo-qt-voice-fallback-")
        self.settings_path = Path(self.temporary.name) / "app_settings.json"
        self.settings_patch = patch.object(C, "SETTINGS_FILE", self.settings_path)
        self.settings_patch.start()
        self.output_patch = patch.object(
            C, "OUTPUT_DIR", Path(self.temporary.name) / "output")
        self.output_patch.start()
        self.controllers = []
        self.pages = []
        self.studio = SimpleNamespace(create_page=None, set_status_text=Mock())
        self.controller = self.make_controller()
        self.create_page = self.make_create_page(self.controller)
        self.studio.create_page = self.create_page

    def tearDown(self):
        for page in reversed(self.pages):
            delete_qt(page)
        self.app.processEvents()
        for controller in self.controllers:
            controller._timer.stop()
        self.settings_patch.stop()
        self.output_patch.stop()
        self.temporary.cleanup()

    def make_controller(self):
        controller = C.Controller()
        controller._timer.stop()
        controller._voices = {VOICE: "kokoro-heart"}
        controller.load_voices = Mock(return_value=[VOICE])
        controller.load_reels_creds = Mock(return_value=("", ""))
        controller.load_ai_key = Mock(return_value="")
        self.controllers.append(controller)
        return controller

    def make_create_page(self, controller):
        page = CreatePage(controller, self.studio)
        self.pages.append(page)
        return page

    def make_settings_page(self):
        # Building Settings must not probe accounts or inspect output counts.
        with patch.object(SettingsPage, "_probe_accounts", return_value=None), \
                patch.object(SettingsPage, "_refresh_counts", return_value=None):
            page = DefaultsOnlySettingsPage(self.controller, self.studio)
        self.pages.append(page)
        return page

    def test_full_settings_builds_the_real_accounts_and_secret_widgets(self):
        with patch.object(SettingsPage, "_probe_accounts", return_value=None), \
                patch.object(SettingsPage, "_refresh_counts", return_value=None):
            page = SettingsPage(self.controller, self.studio)
        self.pages.append(page)
        self.assertEqual(page.yt_badge.text(), "Checking…")
        self.assertEqual(page.ig_badge.text(), "Checking…")
        buttons = [b.text() for b in page.findChildren(QtWidgets.QPushButton)]
        self.assertIn("Connect channel", buttons)
        # 2026-12-18: "Connect with Meta" used to sit in the primary slot and
        # open Meta's developer site -- the owner's words were "the test
        # connection to meta button just takes me to meta dev page". The primary
        # slot now holds a button that probes, and the dashboard is a link that
        # admits it is a link.
        self.assertIn("Test connection", buttons)
        self.assertIn("Open the Meta dashboard", buttons)
        self.assertNotIn("Connect with Meta", buttons)
        seen = []
        page.ig_token.textChanged.connect(seen.append)
        page.ig_token.setText("typed")
        self.assertEqual(seen[-1], "typed")
        self.assertFalse(page.isVisible())

    def test_settings_fills_and_centres_at_three_window_sizes(self):
        with patch.object(SettingsPage, "_probe_accounts", return_value=None), \
                patch.object(SettingsPage, "_refresh_counts", return_value=None):
            page = SettingsPage(self.controller, self.studio)
        host = QtWidgets.QMainWindow()
        central = QtWidgets.QWidget()
        host.setCentralWidget(central)
        layout = QtWidgets.QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        sidebar = QtWidgets.QWidget()
        sidebar.setFixedWidth(T.SIDEBAR_WIDTH)
        layout.addWidget(sidebar)
        layout.addWidget(page, 1)
        try:
            for width in (1080, 1240, 1600):
                with self.subTest(width=width):
                    host.resize(width, 848)
                    host.show()
                    for _ in range(8):
                        self.app.processEvents()
                    group = page.findChild(QtWidgets.QWidget, "SettingsBody")
                    self.assertIsNotNone(group)
                    parent = group.parentWidget()
                    left = group.x() - T.PAGE_PAD_X
                    right = (parent.width() - T.PAGE_PAD_X
                             - group.x() - group.width())
                    self.assertLessEqual(abs(left - right), 2,
                                         f"unequal side space: {left}/{right}")
                    body_width = parent.width() - 2 * T.PAGE_PAD_X
                    self.assertGreaterEqual(group.width(), body_width * 0.70)
                    self.assertLessEqual(group.width(),
                                         T.CONTENT_MAX + T.S_40)
                    self.assertGreaterEqual(page._stack.width(), 560)
                    for index in range(page._stack.count()):
                        page._stack.setCurrentIndex(index)
                        self.app.processEvents()
                        scroll = page.findChild(QtWidgets.QScrollArea)
                        self.assertIsNotNone(scroll,
                                             "the settings page lost its scroller")
                        section = page._stack.currentWidget()
                        column = section.layout().itemAt(0).widget()
                        self.assertLessEqual(column.width(),
                                             scroll.viewport().width() + 1)
                        bar = scroll.verticalScrollBar()
                        bar.setValue(bar.maximum())
                        self.app.processEvents()
                        last = column.layout().itemAt(
                            column.layout().count() - 2).widget()
                        if last is not None:
                            bottom = last.mapTo(
                                scroll.viewport(),
                                QtCore.QPoint(0, last.height())).y()
                            self.assertLessEqual(
                                bottom, scroll.viewport().height() + 2,
                                f"section {index} ends {bottom}px down the viewport")
                        bar.setValue(0)
        finally:
            host.close()
            delete_qt(page)
            delete_qt(host)

    def test_current_ui_reads_the_real_create_control(self):
        for expected in (True, False):
            with self.subTest(voice_fallback=expected):
                self.create_page.voice_fallback.setChecked(expected)
                self.assertIs(self.create_page.current_ui()["voice_fallback"], expected)
                self.assertFalse(self.create_page.isVisible())

    def test_settings_control_round_trips_both_values_and_applies_to_create(self):
        settings = self.make_settings_page()
        for expected in (True, False):
            with self.subTest(voice_fallback=expected):
                settings.def_fallback.setChecked(expected)
                settings._save_defaults()

                saved = json.loads(self.settings_path.read_text(encoding="utf-8"))
                self.assertIs(saved["voice_fallback"], expected)
                self.assertIs(self.create_page.voice_fallback.isChecked(), expected)
                self.assertIs(self.create_page.current_ui()["voice_fallback"], expected)

                restored_controller = self.make_controller()
                restored_page = self.make_create_page(restored_controller)
                restored_page.apply_defaults(restored_controller.restore_settings())
                self.assertIs(restored_page.voice_fallback.isChecked(), expected)
                self.assertIs(restored_page.current_ui()["voice_fallback"], expected)

                settings.def_fallback.setChecked(not expected)
                settings._seed_defaults()
                self.assertIs(settings.def_fallback.isChecked(), expected)
                self.assertFalse(settings.isVisible())

    def test_failed_default_save_is_not_applied_or_announced(self):
        settings = self.make_settings_page()
        settings.def_fallback.setChecked(True)
        with patch("safe_state.write_json", return_value=False):
            settings._save_defaults()
        self.assertFalse(self.settings_path.exists())
        self.assertFalse(self.create_page.voice_fallback.isChecked())
        self.studio.set_status_text.assert_called_with(
            "Defaults NOT saved. Check disk space and folder permissions.")

    def test_generate_passes_the_control_value_to_voice_selection(self):
        for expected in (True, False):
            with self.subTest(voice_fallback=expected):
                self.create_page.voice_fallback.setChecked(expected)
                ui = self.create_page.current_ui()
                ui["topic"] = "Voice fallback regression test"
                with patch.object(self.controller, "voice_key", return_value="test-voice") as voice_key, \
                        patch("controller_qt.threading.Thread") as thread:
                    thread.return_value.is_alive.return_value = False
                    self.assertIsNone(self.controller.generate(ui))

                voice_key.assert_called_once_with(ui["voice_label"], expected)
                cfg = thread.call_args.kwargs["args"][1]
                self.assertIs(cfg["voice_fallback"], expected)
                self.assertEqual(cfg["voice"], "test-voice")
                thread.return_value.start.assert_called_once_with()

    def test_voice_key_keeps_its_process_wide_api(self):
        for expected in (True, False):
            with self.subTest(voice_fallback=expected), patch.dict(os.environ), \
                    patch.object(self.controller, "voice_pair",
                                 return_value=("test-voice", None)):
                os.environ.pop("VOICE_FALLBACK", None)
                if not expected:
                    os.environ["VOICE_FALLBACK"] = "allow"

                self.assertEqual(self.controller.voice_key(VOICE, expected),
                                 "test-voice")
                self.assertEqual(os.environ.get("VOICE_FALLBACK"),
                                 "allow" if expected else None)

    def test_work_entry_reapplies_saved_voice_fallback(self):
        for expected in (True, False):
            with self.subTest(voice_fallback=expected):
                observed = []

                async def inert_run_all(*args):
                    observed.append(os.environ.get("VOICE_FALLBACK"))
                    return []

                cfg = {"niche": "Finance", "voice": "test-voice",
                       "voice_fallback": expected}
                with patch.dict(os.environ), \
                        patch.dict(sys.modules, {"main": SimpleNamespace(
                            run_automation_pipeline=Mock())}), \
                        patch.object(self.controller, "_run_all",
                                     side_effect=inert_run_all), \
                        patch.object(self.controller, "_ring"):
                    os.environ.pop("VOICE_FALLBACK", None)
                    if not expected:
                        os.environ["VOICE_FALLBACK"] = "allow"

                    self.controller._work(["Voice fallback regression test"], cfg)

                self.assertEqual(observed,
                                 ["allow" if expected else None])

    def test_resume_reapplies_saved_voice_fallback_at_actual_work_entry(self):
        for expected in (True, False):
            with self.subTest(voice_fallback=expected):
                observed = []

                async def inert_run_all(*args):
                    observed.append(os.environ.get("VOICE_FALLBACK"))
                    return []

                cfg = {"niche": "Finance", "voice": "test-voice",
                       "voice_fallback": expected}
                topics = ["Voice fallback regression test"]
                self.controller.resume_state = (topics, cfg)
                with patch.dict(os.environ), \
                        patch.dict(sys.modules, {"main": SimpleNamespace(
                            run_automation_pipeline=Mock())}), \
                        patch.object(self.controller, "_run_all",
                                     side_effect=inert_run_all), \
                        patch.object(self.controller, "_ring"), \
                        patch("controller_qt.threading.Thread") as thread:
                    thread.return_value.is_alive.return_value = False

                    def run_worker_inline():
                        kwargs = thread.call_args.kwargs
                        kwargs["target"](*kwargs["args"])

                    thread.return_value.start.side_effect = run_worker_inline
                    os.environ.pop("VOICE_FALLBACK", None)
                    if not expected:
                        os.environ["VOICE_FALLBACK"] = "allow"

                    self.controller.resume_batch()

                self.assertEqual(observed,
                                 ["allow" if expected else None])
                thread.return_value.start.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
