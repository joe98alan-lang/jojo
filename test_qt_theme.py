"""Hermetic offscreen proof of JOJO's shared Qt visual system."""
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["JOJO_TEST"] = "1"
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from PySide6 import QtCore, QtGui, QtWidgets
from shiboken6 import delete as delete_qt

import app_qt as A
import controller_qt as C
import first_run as FR
import theme as T
from wizard_qt import SetupWizard


class QtThemeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix="jojo-qt-theme-")
        cls.app = A.build_app()
        cls.patches = [
            patch.object(C, "OUTPUT_DIR", Path(cls.temporary.name) / "output"),
            patch.object(C, "SETTINGS_FILE",
                         Path(cls.temporary.name) / "app_settings.json"),
            patch.object(C, "get_stats", return_value=(0, 0, 0, 0)),
            patch.object(C.Controller, "load_voices",
                         return_value=["English Female - Heart (offline)"]),
            patch.object(C.Controller, "restore_settings", return_value={}),
            patch.object(C.Controller, "load_reels_creds", return_value=("", "")),
            patch.object(C.Controller, "probe_accounts", return_value=None),
            patch.object(C.Controller, "stats", return_value=(0, 0, 0, 0)),
            patch.object(C.Controller, "finished_videos", return_value=[]),
            patch.object(A.CreatePage, "_warm_preview", return_value=None),
            patch.object(A.SettingsPage, "_probe_accounts", return_value=None),
            patch.object(A.SettingsPage, "_refresh_counts", return_value=None),
        ]
        for item in cls.patches:
            item.start()
        cls.controller = C.Controller()
        cls.controller._timer.stop()
        cls.studio = A.Studio(cls.controller)

    @classmethod
    def tearDownClass(cls):
        cls.studio.close()
        delete_qt(cls.studio)
        delete_qt(cls.controller)
        cls.app.processEvents()
        for item in reversed(cls.patches):
            item.stop()
        cls.temporary.cleanup()

    def setUp(self):
        self.studio.resize(1240, 848)
        self.studio._go(0, "Make")
        self.settle()

    def settle(self):
        for _ in range(4):
            self.app.processEvents()

    def test_brand_tokens_and_global_stylesheet_are_real(self):
        expected = {
            "CANVAS": "#14213D", "SIDEBAR": "#101A30",
            "SURFACE": "#1B2B49", "INK": "#F4EDE0",
            "BODY": "#E5DDCF", "ACCENT": "#FF6B5B",
            "ON_ACCENT": "#14213D", "PRIMARY": "#FF6B5B",
        }
        for name, value in expected.items():
            self.assertEqual(getattr(T, name), value, name)
        sheet = A.qss()
        self.assertEqual(self.app.styleSheet(), sheet)
        self.assertNotIn("%(", sheet)
        for value in expected.values():
            self.assertIn(value, sheet)
        self.assertIn("qlineargradient", sheet)
        self.assertIn(f"border-radius: {T.R_CARD}px", sheet)

    def test_every_main_page_renders_on_the_navy_canvas(self):
        self.studio.show()
        try:
            for index, (key, label, _icon, _group) in enumerate(A.NAV):
                with self.subTest(page=key):
                    self.studio._go(index, key)
                    self.settle()
                    page = self.studio._page_for_key[key]
                    self.assertIs(self.studio._stack.currentWidget(), page)
                    self.assertTrue(page.isVisible())
                    self.assertGreaterEqual(page.width(), 700)
                    titles = page.findChildren(QtWidgets.QLabel, "PageTitle")
                    self.assertTrue(titles)
                    self.assertTrue(any(title.text().strip() for title in titles))
                    image = page.grab().toImage()
                    self.assertFalse(image.isNull())
                    self.assertEqual(image.pixelColor(1, 1), QtGui.QColor(T.CANVAS))
        finally:
            self.studio.hide()

    def test_primary_action_is_coral_and_all_settings_sections_render(self):
        self.studio.show()
        try:
            self.settle()
            button = self.studio.create_page.btn_run
            image = self.studio.grab().toImage()
            point = button.mapTo(self.studio, QtCore.QPoint(
                button.width() - 8, button.height() // 2))
            self.assertEqual(image.pixelColor(point), QtGui.QColor(T.ACCENT))

            settings = self.studio._page_for_key["Settings"]
            self.studio._go(len(A.NAV) - 1, "Settings")
            for index, (key, _label, _icon) in enumerate(A.SETTINGS_SECTIONS):
                with self.subTest(section=key):
                    settings._show(key)
                    self.settle()
                    self.assertEqual(settings._stack.currentIndex(), index)
                    self.assertEqual(settings._nav[key].property("active"), "true")
                    # A section is a reading column, not a window: page_shell
                    # owns the only scroller on the page, and the column has to
                    # fit inside it. Asking the section for .widget() was the
                    # old shape and proved nothing about the new one.
                    section = settings._stack.currentWidget()
                    self.assertFalse(section.grab().toImage().isNull())
                    scroll = settings.findChild(QtWidgets.QScrollArea)
                    self.assertIsNotNone(scroll, "the settings page lost its scroller")
                    column = section.layout().itemAt(0).widget()
                    self.assertLessEqual(column.width(), scroll.viewport().width() + 1)
                    self.assertLessEqual(column.width(), 841)
        finally:
            self.studio.hide()

    def test_clips_tabs_and_controls_fit_the_smallest_window(self):
        self.studio.show()
        self.studio.resize(T.WINDOW_MIN_W, T.WINDOW_MIN_H)
        self.studio._go(1, "Clips")
        clips = self.studio._page_for_key["Clips"]
        try:
            for index in range(clips.tabs.count()):
                with self.subTest(tab=index):
                    clips.tabs.setCurrentIndex(index)
                    self.settle()
                    tab = clips.tabs.currentWidget()
                    for button in tab.findChildren(QtWidgets.QPushButton):
                        if not button.isVisible():
                            continue
                        right = button.mapTo(tab, QtCore.QPoint(button.width(), 0)).x()
                        self.assertLessEqual(right, tab.width() + 1, button.text())
                        self.assertGreaterEqual(
                            button.width(), button.sizeHint().width() + 8,
                            button.text())
                    for checkbox in tab.findChildren(QtWidgets.QCheckBox):
                        self.assertLessEqual(checkbox.sizeHint().width(), tab.width() - 18,
                                             checkbox.text())
            preview_buttons = [clips.play_btn, clips.preview_btn,
                               clips.export_btn, clips.batch_btn]
            for button in preview_buttons:
                self.assertGreaterEqual(
                    button.width(), button.sizeHint().width() + 8,
                    button.text())
        finally:
            self.studio.hide()

    def test_source_actions_do_not_overlap_at_laptop_height(self):
        self.studio.show()
        self.studio.resize(1280, 720)
        self.studio._go(1, "Clips")
        clips = self.studio._page_for_key["Clips"]
        clips.tabs.setCurrentIndex(0)
        self.settle()
        body = clips.source_tab.widget()
        link_rect = QtCore.QRect(
            clips.link_input.mapTo(body, QtCore.QPoint(0, 0)),
            clips.link_input.size())
        fetch_rect = QtCore.QRect(
            clips.link_btn.mapTo(body, QtCore.QPoint(0, 0)),
            clips.link_btn.size())
        auto_rect = QtCore.QRect(
            clips.auto_btn.mapTo(body, QtCore.QPoint(0, 0)),
            clips.auto_btn.size())
        self.assertFalse(auto_rect.intersects(link_rect), "auto action covers link field")
        self.assertFalse(auto_rect.intersects(fetch_rect), "auto action covers Fetch")
        self.assertGreater(clips.source_tab.verticalScrollBar().maximum(), 0)
        self.assertEqual(clips.source_tab.horizontalScrollBar().maximum(), 0)

    def test_wizard_renders_without_network_or_key_writes(self):
        step = {"id": "theme-test", "title": "Connect your workspace",
                "why": "Add the keys JOJO needs.", "hint": "Keys stay here.",
                "keys": ["GEMINI_API_KEY"], "probe": lambda: (False, "Not checked.")}
        with patch.object(FR, "STEPS", [step]), \
                patch.object(FR, "_env", return_value=""), \
                patch.object(FR, "net_ok", return_value=False), \
                patch.object(FR, "_save") as save:
            wizard = SetupWizard()
            try:
                wizard.show()
                self.settle()
                self.assertEqual(wizard.title.text(), step["title"])
                self.assertTrue(wizard.findChildren(A.Badge))
                self.assertFalse(wizard.grab().toImage().isNull())
                save.assert_not_called()
            finally:
                wizard.close()
                delete_qt(wizard)

    def test_a_link_with_nothing_behind_it_does_not_look_alive(self):
        """Measured 2026-12-18 on the owner's screen: three shipped rows offered
        an "Instagram" link, two of them had no permalink at all, and every one
        of them was painted in the same accent colour and the same pointing
        hand. The QSS put `QPushButton[link="true"]` after the generic
        `QPushButton:disabled` rule, so a dead link wore the live link's
        colour — the interface promised an address it did not have."""
        src = (ROOT / "app_qt.py").read_text(encoding="utf-8")
        base = src.find('QPushButton[link="true"] {')
        dead = src.find('QPushButton[link="true"]:disabled')
        self.assertGreater(base, -1, "the link style is gone from the theme")
        self.assertGreater(dead, base,
                           "a disabled link must be styled AFTER the live rule")
        self.assertIn("%(DISABLED_TEXT)s", src[dead:dead + 160])
        loop = src[src.find('b = link_btn(_l)'):]
        self.assertIn("b.setCursor(QtCore.Qt.ArrowCursor)",
                      loop[:900], "a dead link still offers a pointing hand")

    def test_qt_presentation_has_no_stale_hex_colours(self):
        pattern = re.compile(r"#[0-9a-fA-F]{6}\b")
        for name in ("app_qt.py", "clip_page.py", "wizard_qt.py", "qt_icons.py"):
            source = (ROOT / name).read_text(encoding="utf-8")
            self.assertIsNone(pattern.search(source), name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
