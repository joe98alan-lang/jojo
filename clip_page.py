import copy
import datetime as dt
import getpass
import json
import math
import os
from pathlib import Path
import re
import sys
import uuid

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget

import theme as T
from app_qt import flow_row, wrap



def _label(text, name=None):
    widget = QtWidgets.QLabel(text)
    widget.setWordWrap(True)
    widget.setTextFormat(QtCore.Qt.PlainText)
    if name:
        widget.setObjectName(name)
    return widget


def _destination_label(row):
    status = str(row.get("status") or "unknown")
    if status == "published":
        return f"{row.get('destination')} published ({row.get('platform_id') or 'no platform id'})"
    reason = str(row.get("reason") or "").strip()[:90]
    return f"{row.get('destination')} {status}" + (f": {reason}" if reason else "")


def _button(text, action, primary=False):
    widget = QtWidgets.QPushButton(text)
    widget.setProperty("primary" if primary else "ghost", "true")
    widget.ensurePolished()
    widget.setMinimumHeight(max(T.H_MD, widget.sizeHint().height()))
    # Qt can under-measure text after QSS applies its font and padding.
    widget.setMinimumWidth(widget.sizeHint().width() + 8)
    widget.setCursor(QtCore.Qt.PointingHandCursor)
    widget.clicked.connect(action)
    return widget


def _scroll_tab():
    scroll = QtWidgets.QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
    # This used to pin the horizontal bar off, which is the same mistake the main
    # pages just fixed: a tab whose rows need more width than the window has
    # paints the rest past the right edge, where no bar and no scroll can reach
    # it. Each tab is one column, so there is nothing to fold under it and the
    # bar is the only honest answer.
    scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
    scroll.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
    body = QtWidgets.QWidget()
    scroll.setWidget(body)
    return scroll, body


# The names the machine gives a cut before a person has named it. None of them
# belong on a published video, so the export door says so out loud.
_UNTITLED = {"untitled cut", "untitled", "new cut", "cut", "manual cut"}


def _needs_a_name(title) -> bool:
    """True when a cut carries the machine's placeholder instead of a name.

    The times are stripped before comparing -- "Manual cut 00:07 – 00:37" is a
    placeholder with a stamp on it. The comparison keeps every alphabet: an
    Arabic headline is a name, and an ASCII-only test called all of them
    unnamed.
    """
    t = re.sub(r"\d+(?::\d+)*", " ", str(title or "").casefold())
    t = " ".join(re.sub(r"[^\w\s]", " ", t, flags=re.U).split())
    return (not t) or t in _UNTITLED or t.startswith("manual cut")


def _p(n, word):
    """One clip is '1 clip'. '1 clip(s)' is what a spreadsheet says."""
    return f"{int(n or 0)} {word}" + ("" if int(n or 0) == 1 else "s")


def _seconds(value):
    return f"{int(value) // 60:02d}:{value % 60:05.2f}"


class ClipsPage(QtWidgets.QWidget):
    def __init__(self, controller, window=None):
        super().__init__(window)
        self.controller = controller
        self.project = None
        self.project_path = ""
        self.candidate_id = ""
        self.process = None
        self.job_path = None
        self._stdout = ""
        self._stderr = ""
        self._loading = False
        self._preview_path = ""
        self._playing_render = False
        self._last_outputs = []
        self._job_action = ""
        self._job_params = {}
        self._save_timer = QtCore.QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(350)
        self._save_timer.timeout.connect(self._save_edit)

        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(T.PAGE_PAD_X, T.PAGE_PAD_Y, T.PAGE_PAD_X,
                                 T.S_16)
        outer.setSpacing(T.CARD_GAP)
        outer.addWidget(_label("CLIPS", "Eyebrow"))
        head = QtWidgets.QHBoxLayout()
        head.addWidget(_label("Turn a good moment into a short", "PageTitle"), 1)
        self.open_project_btn = _button("Open project", self._open_project)
        head.addWidget(self.open_project_btn)
        outer.addLayout(head)
        outer.addWidget(_label("Owned or permitted sources. Real words, editable cuts, local exports. Uploads only when you sign them.", "Subtitle"))

        split = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.setMinimumWidth(330)
        split.addWidget(self.tabs)
        self.source_tab, self.source_body = _scroll_tab()
        self.moments_tab, self.moments_body = _scroll_tab()
        self.finish_tab, self.finish_body = _scroll_tab()
        self.tabs.addTab(self.source_tab, "1  Source")
        self.tabs.addTab(self.moments_tab, "2  Moments")
        self.tabs.addTab(self.finish_tab, "3  Finish")
        self._build_source()
        self._build_moments()
        self._build_finish()
        preview = self._build_preview()
        split.addWidget(preview)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 1)
        split.setSizes([480, 500])
        outer.addWidget(split, 1)

        self.status = _label("No source loaded. Choose a local video or paste a permitted link.", "RowHint")
        outer.addWidget(self.status)
        foot = QtWidgets.QHBoxLayout()
        self.progress = QtWidgets.QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.cancel_btn = _button("Cancel job", self._cancel)
        self.cancel_btn.setEnabled(False)
        foot.addWidget(self.progress, 1)
        foot.addWidget(self.cancel_btn)
        outer.addLayout(foot)
        self._controls = [self.tabs, self.open_project_btn, self.link_btn, self.auto_btn, self.preflight_btn, self.resume_btn, self.import_btn,
                          self.transcribe_btn, self.suggest_btn, self.review_btn,
                          self.manual_btn, self.remove_btn, self.preview_btn,
                          self.export_btn, self.batch_btn, self.proof_btn]
        self._mutation_controls = [self.link_input, self.source_input, self.rights_basis, self.rights_note,
                                   self.rights_confirm, self.language, self.model, self.auto_count,
                                   self.publish_check, self.channel_input,
                                   self.min_length, self.max_length, self.count,
                                   self.candidates, self.title, self.start, self.end,
                                   self.layout_choice, self.crop_x, self.captions_on,
                                   self.caption_table, self.export_approval]
        self._update_enabled()

    def _build_source(self):
        lay = QtWidgets.QVBoxLayout(self.source_body)
        lay.setSpacing(12)
        lay.addWidget(_label("Fetch a video from a public link", "CardTitle"))
        lay.addWidget(_label("Paste a YouTube, Instagram, Facebook, X or other yt-dlp-supported public video link.", "RowHint"))
        link_row = QtWidgets.QHBoxLayout()
        self.link_input = QtWidgets.QLineEdit()
        self.link_input.setPlaceholderText("https://www.youtube.com/watch?v=...")
        self.link_input.returnPressed.connect(self._import_link)
        link_row.addWidget(self.link_input, 1)
        self.link_btn = _button("Fetch video", self._import_link, True)
        link_row.addWidget(self.link_btn)
        lay.addLayout(link_row)
        auto_row = QtWidgets.QHBoxLayout()
        self.auto_count = QtWidgets.QSpinBox()
        self.auto_count.setRange(1, 3)
        self.auto_count.setValue(1)
        self.auto_count.setSuffix(" clip")

        def _plural(_n):
            # "1 clip(s)" is a spreadsheet in a sentence.
            self.auto_count.setSuffix(" clips" if _n != 1 else " clip")
        self.auto_count.valueChanged.connect(_plural)
        _plural(self.auto_count.value())
        self.auto_count.setAccessibleName("Maximum automatic clips")
        auto_row.addWidget(self.auto_count)
        self.auto_btn = _button("Auto clip complete events", self._auto_link, True)
        auto_row.addWidget(self.auto_btn, 1)
        lay.addLayout(auto_row)
        publish_box = QtWidgets.QVBoxLayout()
        publish_box.setSpacing(6)
        self.publish_check = QtWidgets.QCheckBox(
            "Publish to YouTube once each clip is verified")
        self.publish_check.setAccessibleName("Auto publish to YouTube")
        self.publish_check.setEnabled(False)
        self.publish_check.setToolTip(
            "Uploads only exports whose bytes verify against this project's source. "
            "Needs the exact channel ID and a loaded project.")
        publish_box.addWidget(self.publish_check)
        publish_row = QtWidgets.QHBoxLayout()
        self.channel_input = QtWidgets.QLineEdit()
        self.channel_input.setPlaceholderText("Channel ID (UC…)")
        self.channel_input.setToolTip("The exact YouTube channel ID (UC…) the "
                                      "clips may be published to. Uploads are "
                                      "refused against any other channel.")
        self.channel_input.setAccessibleName("YouTube channel ID")
        # QCheckBox has no setWordWrap, so the sentence and the field cannot
        # share a row and both keep their size: a 190px floor on this field
        # made the row the widest child of the Source tab, and at the
        # minimum window everything on that tab -- "Fetch video" included --
        # hung 120px past its own edge behind a horizontal scrollbar. The
        # field gets a row of its own.
        self.channel_input.setMinimumWidth(120)
        self.channel_input.setMaximumWidth(280)
        # A stretch on a width-capped field makes Qt centre it in the leftover
        # cell, so the box hung under the checkbox instead of lining up with
        # the rest of the form. It sits left, at its own width.
        publish_row.addWidget(self.channel_input)
        publish_row.addStretch(1)
        publish_box.addLayout(publish_row)
        lay.addLayout(publish_box)
        configured_channel = os.environ.get("YOUTUBE_CHANNEL_ID") or os.environ.get("YT_EXPECTED_CHANNEL_ID") or ""
        if configured_channel:
            self.channel_input.setText(configured_channel)
        self.preflight_btn = _button("Check readiness first", self._preflight)
        lay.addWidget(self.preflight_btn)
        self.resume_btn = _button("Resume saved auto-clip run", self._resume_auto)
        lay.addWidget(self.resume_btn)
        lay.addWidget(_label(
            "Up to three cuts, each proven before it lands here. Nothing "
            "uploads from this button.", "RowHint"))
        self.auto_btn.setToolTip(
            "Auto clip downloads at 480p or lower, measures scenes, audio and "
            "visual cues, transcribes with a cached model, and needs the "
            "installed local AI to accept one complete 3-60 second event. "
            "Captions are proven and uncertain payoffs refused before an "
            "export. Fewer events pass, fewer cuts appear. Resume keeps the "
            "verified ones. An upload happens only with the publish box "
            "ticked, the exact channel ID and a signed per-source policy.")
        lay.addWidget(_label("Or choose a local video", "CardTitle"))
        self.source_input = QtWidgets.QLineEdit()
        self.source_input.setPlaceholderText("Video file on this computer")
        self.source_input.returnPressed.connect(self._import_source)
        lay.addWidget(self.source_input)
        row = flow_row(lay, T.S_8)
        row.addWidget(_button("Choose file", self._browse))
        row.addWidget(_button("Choose from Library", self._browse_library))
        self.import_btn = _button("Import local video", self._import_source)
        row.addWidget(self.import_btn)
        self.rights_basis = QtWidgets.QComboBox()
        for text, value in [("I own this video and its audio", "owned"),
                            ("I have editing / commercial permission", "licensed"),
                            ("Public domain, including the audio", "public_domain")]:
            self.rights_basis.addItem(text, value)
        lay.addWidget(self.rights_basis)
        self.rights_note = QtWidgets.QLineEdit()
        self.rights_note.setMaxLength(2000)
        self.rights_note.setPlaceholderText("Rights record: owner, permission or licence reference")
        lay.addWidget(self.rights_note)
        self.rights_confirm = QtWidgets.QCheckBox("I may download, edit and reuse this video.")
        lay.addWidget(self.rights_confirm)
        lay.addWidget(_label("A popular or downloadable video is not automatically reusable. One video per import; no private links, playlists or livestreams. Uploading requires a signed publish policy.", "RowHint"))
        self.source_info = _label("No source loaded.", "CardHint")
        lay.addWidget(self.source_info)
        language_row = flow_row(lay, T.S_8)
        self.language = QtWidgets.QComboBox()
        for name, code in [("Detect language", ""), ("English", "en"),
                           ("Arabic", "ar"), ("Hindi", "hi"), ("Spanish", "es"),
                           ("French", "fr"), ("Portuguese", "pt")]:
            self.language.addItem(name, code)
        self.model = QtWidgets.QComboBox()
        self.model.addItem("Small · clearer Arabic/English · cached only", "small")
        self.model.addItem("Base · cached only", "base")
        self.model.addItem("Tiny · lighter", "tiny")
        language_row.addWidget(self.language)
        language_row.addWidget(self.model)
        lay.addLayout(language_row)
        self.transcribe_btn = _button("Transcribe once", self._transcribe)
        lay.addWidget(self.transcribe_btn)
        lay.addWidget(_label("Offline speech recognition. Missing models are reported, never downloaded automatically. Correct names, numbers and dialect before exporting.", "RowHint"))
        lay.addStretch(1)

    def _build_moments(self):
        lay = QtWidgets.QVBoxLayout(self.moments_body)
        lay.addWidget(_label("Find the moments worth cutting", "CardTitle"))
        controls = flow_row(lay, T.S_8)
        self.min_length = QtWidgets.QSpinBox()
        self.min_length.setRange(3, 180)
        self.min_length.setValue(15)
        self.min_length.setSuffix("s min")
        self.max_length = QtWidgets.QSpinBox()
        self.max_length.setRange(3, 180)
        self.max_length.setValue(60)
        self.max_length.setSuffix("s max")
        self.count = QtWidgets.QSpinBox()
        self.count.setRange(1, 12)
        self.count.setValue(5)
        self.count.setSuffix(" clips")

        def _plural(_n):
            self.count.setSuffix(" clips" if _n != 1 else " clip")
        self.count.valueChanged.connect(_plural)
        _plural(self.count.value())
        for widget in [self.min_length, self.max_length, self.count]:
            controls.addWidget(widget)
        lay.addLayout(controls)
        self.suggest_btn = _button("Find transcript moments", self._suggest, True)
        self.review_btn = _button("Review with installed local AI", self._review)
        lay.addWidget(self.suggest_btn)
        lay.addWidget(self.review_btn)
        lay.addWidget(_label("First pass uses sentence boundaries and text cues. Local AI review is optional, requires a running local model, and never guarantees virality.", "RowHint"))
        self.candidates = QtWidgets.QListWidget()
        # A candidate row is a time span plus a line of spoken text, and the
        # text is often Arabic and often longer than the pane. Without the
        # wrap the list grew a horizontal scrollbar inside a vertical page and
        # cut the sentence mid-word.
        self.candidates.setWordWrap(True)
        self.candidates.setTextElideMode(QtCore.Qt.ElideNone)
        self.candidates.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.candidates.currentItemChanged.connect(self._select_candidate)
        self.candidates.itemChanged.connect(self._candidate_checked)
        lay.addWidget(self.candidates, 1)
        self.reason = _label("No moments yet. Transcribe to get suggestions, or mark a cut yourself.", "RowHint")
        lay.addWidget(self.reason)
        row = QtWidgets.QHBoxLayout()
        self.manual_btn = _button("Add manual cut", self._add_manual)
        self.remove_btn = _button("Remove selected", self._remove_candidate)
        row.addWidget(self.manual_btn)
        row.addWidget(self.remove_btn)
        lay.addLayout(row)

    def _build_finish(self):
        lay = QtWidgets.QVBoxLayout(self.finish_body)
        lay.setSpacing(10)
        lay.addWidget(_label("Name the cut and set its shape", "CardTitle"))
        self.title = QtWidgets.QLineEdit()
        self.title.setPlaceholderText("Accurate title for this excerpt")
        self.title.setMaxLength(120)
        self.title.textEdited.connect(self._edit_changed)
        lay.addWidget(self.title)
        self.title_hint = _label("", "RowHint")
        lay.addWidget(self.title_hint)
        row = QtWidgets.QHBoxLayout()
        self.start = QtWidgets.QDoubleSpinBox()
        self.end = QtWidgets.QDoubleSpinBox()
        for widget, prefix in [(self.start, "In "), (self.end, "Out ")]:
            widget.setDecimals(2)
            widget.setRange(0, 7200)
            widget.setPrefix(prefix)
            widget.setSuffix(" s")
            widget.setSingleStep(0.1)
            widget.valueChanged.connect(self._boundary_changed)
            row.addWidget(widget)
        lay.addLayout(row)
        set_row = QtWidgets.QHBoxLayout()
        set_row.addWidget(_button("Set in at playhead", lambda: self._set_boundary(self.start)))
        set_row.addWidget(_button("Set out at playhead", lambda: self._set_boundary(self.end)))
        lay.addLayout(set_row)
        self.layout_choice = QtWidgets.QComboBox()
        for label, value in [("Portrait · fit, keep the whole picture", "portrait-fit"),
                             ("Portrait · crop, choose horizontal focus", "portrait-crop"),
                             ("Square · fit", "square-fit"),
                             ("Original shape", "original")]:
            self.layout_choice.addItem(label, value)
        self.layout_choice.currentIndexChanged.connect(self._edit_changed)
        lay.addWidget(self.layout_choice)
        crop_row = QtWidgets.QHBoxLayout()
        crop_row.addWidget(_label("Crop focus"))
        self.crop_x = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.crop_x.setRange(0, 100)
        self.crop_x.setValue(50)
        self.crop_x.valueChanged.connect(self._edit_changed)
        crop_row.addWidget(self.crop_x, 1)
        lay.addLayout(crop_row)
        self.captions_on = QtWidgets.QCheckBox("Burn captions into the video")
        self.captions_on.setChecked(True)
        self.captions_on.toggled.connect(self._edit_changed)
        lay.addWidget(self.captions_on)
        lay.addWidget(_label("If captions already appear in the original, turn these off. Double-click words to correct them; click a caption to hear its source.", "RowHint"))
        self.caption_table = QtWidgets.QTableWidget(0, 3)
        self.caption_table.setHorizontalHeaderLabels(["From", "To", "Caption"])
        self.caption_table.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeToContents)
        self.caption_table.horizontalHeader().setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeToContents)
        self.caption_table.horizontalHeader().setSectionResizeMode(2, QtWidgets.QHeaderView.Stretch)
        self.caption_table.verticalHeader().hide()
        self.caption_table.setWordWrap(True)
        self.caption_table.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.caption_table.cellChanged.connect(self._edit_changed)
        self.caption_table.cellClicked.connect(self._seek_caption)
        lay.addWidget(self.caption_table, 1)
        caption_row = flow_row(lay, T.S_8)
        caption_row.addWidget(_button("Add caption", self._add_caption))
        caption_row.addWidget(_button("Remove caption", self._remove_caption))
        caption_row.addWidget(_button("Check captions", self._check_captions))
        self.caption_proof_label = _label("Caption proof not checked.", "RowHint")
        lay.addWidget(self.caption_proof_label)
        self.export_approval = QtWidgets.QCheckBox("I reviewed this cut, captions and rights.")
        self.export_approval.toggled.connect(self._update_enabled)
        lay.addWidget(self.export_approval)

    def _build_preview(self):
        frame = QtWidgets.QFrame()
        frame.setProperty("card", "true")
        frame.setMinimumWidth(300)
        lay = QtWidgets.QVBoxLayout(frame)
        lay.setContentsMargins(T.CARD_PAD_X, T.CARD_PAD_Y, T.CARD_PAD_X,
                               T.CARD_PAD_Y)
        self.preview_label = _label("Watch the source, then preview the actual edit", "CardTitle")
        lay.addWidget(self.preview_label)
        # The player, the transport and the cut buttons are ONE state: they
        # exist once a source exists. Shown greyed-out beforehand they were a
        # black rectangle, a dead slider, five disabled buttons and an empty
        # list -- the card read as broken instead of idle.
        self.transport = wrap()
        tlay = QtWidgets.QVBoxLayout(self.transport)
        tlay.setContentsMargins(0, 0, 0, 0)
        tlay.setSpacing(T.S_12)
        lay.addWidget(self.transport, 1)
        self.preview_hint = _label(
            "Nothing loaded yet.\n"
            "Fetch a video, choose a file you own, or open a saved project.",
            "ClipStage")
        self.preview_hint.setAlignment(QtCore.Qt.AlignCenter)
        # The empty message holds the whole stage, so an idle card reads as a
        # designed empty state instead of a panel with a hole under its title.
        # It is the stage itself now -- the dashed frame the cut will fill --
        # because a 300px column of nothing under two lines of text reads as a
        # broken panel, not as a place where the video goes.
        self.preview_hint.setMinimumHeight(240)
        lay.addWidget(self.preview_hint, 1)
        self.video = QVideoWidget()
        self.video.setMinimumHeight(190)
        tlay.addWidget(self.video, 1)
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio.setVolume(0.7)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)
        self.player.positionChanged.connect(self._position_changed)
        self.player.errorOccurred.connect(lambda error, text: self._status(f"Preview playback: {text}"))
        self.seek = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.seek.setRange(0, 0)
        self.seek.sliderMoved.connect(self.player.setPosition)
        tlay.addWidget(self.seek)
        self.time_label = _label("00:00.00", "RowHint")
        tlay.addWidget(self.time_label)
        self.play_btn = _button("Play / pause", self._play)
        play_row = flow_row(tlay, T.S_8)
        play_row.addWidget(self.play_btn)
        play_row.addWidget(_button("− frame", lambda: self._frame_step(-1)))
        play_row.addWidget(_button("+ frame", lambda: self._frame_step(1)))
        self.source_preview_btn = _button("Source", self._show_source)
        play_row.addWidget(self.source_preview_btn)
        self.preview_btn = _button("Render this preview", self._render_preview)
        tlay.addWidget(self.preview_btn)
        self.export_btn = _button("Export this short", self._export, True)
        tlay.addWidget(self.export_btn)
        self.batch_btn = _button("Export checked cuts", self._export_batch)
        tlay.addWidget(self.batch_btn)
        self.outputs_head = _label("Finished exports", "CardTitle")
        tlay.addWidget(self.outputs_head)
        self.outputs = QtWidgets.QListWidget()
        # A list that scrolls inside a page that already scrolls is a window
        # inside a window: the wheel dies on the way past it. This one sizes to
        # what it holds, five rows at most, and the page scrolls the rest.
        self.outputs.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.outputs.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.outputs.setSizePolicy(QtWidgets.QSizePolicy.Expanding,
                                   QtWidgets.QSizePolicy.Fixed)
        self.outputs.itemDoubleClicked.connect(self._open_output)
        tlay.addWidget(self.outputs)
        self.proof_btn = _button("Check saved upload proofs",
                                 self._publication_proof)
        lay.addWidget(self.proof_btn)
        lay.addWidget(_label(
            "Upload proofs are read from the durable ledger. This page never "
            "uploads, and a technical check is not a viral verdict.",
            "RowHint"))
        return frame

    def _status(self, text):
        self.status.setText(str(text))

    def _browse(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Choose your video", "", "Videos (*.mp4 *.mov *.mkv *.webm *.avi *.m4v);;All files (*)")
        if path:
            self.source_input.setText(path)

    def _browse_library(self):
        base = Path(os.environ.get("JOJO_STATE_DIR") or Path(__file__).resolve().parent / "output")
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Choose from jojo Library", str(base), "Videos (*.mp4 *.mov *.mkv *.webm)")
        if path:
            self.source_input.setText(path)

    def _open_project(self):
        if not self._save_edit():
            return
        from clip_engine import state_root, load_project
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Resume a clipping project", str(state_root() / "projects"), "Clipping project (*.json)")
        if path:
            try:
                self._set_project(load_project(path), path)
            except Exception as exc:
                self._status(f"Could not open project: {exc}")

    def _import_link(self):
        self._import_value(self.link_input.text().strip(), "Paste a public video link first.")

    def _import_source(self):
        self._import_value(self.source_input.text().strip(), "Choose a local video file first.")

    def _publish_gate(self):
        """A signed publish policy needs the exact channel and the loaded source identity."""
        if not self.publish_check.isChecked():
            return True
        channel = self.channel_input.text().strip()
        source = str((self.project or {}).get("id") or "")
        if not channel:
            self._status("Enter the exact YouTube channel ID before publishing.")
            return False
        if len(source) != 64:
            self._status("Publishing needs a loaded project so the source bytes are identified.")
            return False
        return True

    def _publication_fields(self, params):
        params["publish"] = False
        params["destinations"] = []
        if self.publish_check.isChecked():
            params["publish"] = True
            params["destinations"] = ["youtube"]
            params["youtube_channel_id"] = self.channel_input.text().strip()
            params["publication_policy"] = {
                "authorized": True, "scope": "publish_auto_clips",
                "actor": getpass.getuser(), "channel_id": params["youtube_channel_id"],
                "source_sha256": str((self.project or {}).get("id") or ""),
                "authorized_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
        return params

    def _auto_params(self, project_path=None):
        params = {"language": self.language.currentData(), "model": self.model.currentData(),
                  "min_seconds": 3, "max_seconds": 60, "count": self.auto_count.value(),
                  "layout": "portrait-fit", "font_size": 48}
        self._publication_fields(params)
        if project_path:
            params["project_path"] = project_path
        else:
            params["source"] = self.link_input.text().strip()
            params["rights"] = {"basis": self.rights_basis.currentData(),
                                "note": self.rights_note.text().strip()}
        return params

    def _auto_link(self):
        link = self.link_input.text().strip()
        if not link:
            self._status("Paste a public video link first.")
            return
        self._recognize_saved(link)
        if not self.rights_confirm.isChecked() or not self.rights_note.text().strip():
            self._status("Add a rights record and confirm your rights before auto clipping.")
            return
        if not self._publish_gate():
            return
        if self._project_matches(link):
            self._start_job("auto_clip", self._auto_params(self.project_path))
            return
        self._start_job("auto_clip", self._auto_params())

    def _resume_auto(self):
        if not self.project_path:
            self._status("Open or import a project before resuming its auto-clip run.")
            return
        if not self._publish_gate():
            return
        self._start_job("auto_clip", self._auto_params(self.project_path))

    def _preflight(self):
        if not self.rights_confirm.isChecked() or not self.rights_note.text().strip():
            self._status("Add a rights record and confirm your rights before checking readiness.")
            return
        if not self.project_path and not self.link_input.text().strip():
            self._status("Paste a public video link or open a saved project before checking readiness.")
            return
        self._start_job("clip_preflight", self._auto_params(self.project_path or None))

    def _recognize_saved(self, source):
        """A source this machine already holds is loaded, never fetched a second time."""
        from clip_engine import find_saved_project
        try:
            project, path = find_saved_project(source)
        except Exception:
            return False
        if project is None or not self._save_edit():
            return False
        self._set_project(project, path)
        if not self.rights_note.text().strip():
            index = self.rights_basis.findData(project["rights"]["basis"])
            if index >= 0:
                self.rights_basis.setCurrentIndex(index)
            self.rights_note.setText(project["rights"]["note"])
        self._status("This source is already saved here, so nothing was downloaded again. "
                     "Confirm your rights to continue.")
        return True

    def _project_matches(self, source):
        if not self.project or not source:
            return False
        if self.project.get("url") and self.project["url"] == source:
            return True
        saved = self.project.get("source")
        if not saved:
            return False
        try:
            return Path(saved) == Path(source).expanduser().resolve()
        except (OSError, ValueError):
            return False

    def _import_value(self, source, empty_message):
        if not source:
            self._status(empty_message)
            return
        if self._recognize_saved(source):
            return
        if not self.rights_confirm.isChecked() or not self.rights_note.text().strip():
            self._status("Confirm your rights and enter a permission/ownership record before importing.")
            return
        self._start_job("import", {"source": source, "rights": {
            "basis": self.rights_basis.currentData(), "note": self.rights_note.text().strip()}})

    def _transcribe(self):
        if self.project:
            self._start_job("transcribe", {"project_path": self.project_path,
                "language": self.language.currentData(), "model": self.model.currentData()})

    def _suggest(self):
        if self.min_length.value() > self.max_length.value():
            self._status("Minimum length must not exceed maximum length.")
            return
        if self.project:
            self._start_job("suggest", {"project_path": self.project_path,
                "min_seconds": self.min_length.value(), "max_seconds": self.max_length.value(),
                "count": self.count.value()})

    def _review(self):
        if self.project:
            self._start_job("review", {"project_path": self.project_path, "count": self.count.value()})

    def is_busy(self):
        return self.process is not None and self.process.state() != QtCore.QProcess.NotRunning

    def _start_job(self, action, params):
        if self.is_busy():
            self._status("A clipping job is already running.")
            return
        worker = getattr(self.controller, "worker", None)
        if worker and worker.is_alive():
            self._status("Wait for the current jojo render before starting a clipping job.")
            return
        if not self._save_edit():
            return
        # The engine accepts any non-empty title, so a placeholder would ship.
        # A cut leaves the studio named or not at all.
        if action in ("export", "export_batch"):
            _titles = ([params["edit"].get("title")] if "edit" in params
                       else [e.get("title") for e in params.get("edits", [])])
            if any(_needs_a_name(t) for t in _titles):
                self._status("This cut has no title yet. Name it in Finish "
                             "before exporting — \"Untitled cut\" is not a title.")
                return
        self._save_timer.stop()
        try:
            from clip_engine import create_job
            self.job_path = Path(create_job(action, params))
        except Exception as exc:
            self._status(f"Could not prepare job: {exc}")
            return
        self.player.pause()
        self._stdout = self._stderr = ""
        self._job_action = action
        self._job_params = dict(params)
        process = QtCore.QProcess(self)
        process.setProcessChannelMode(QtCore.QProcess.SeparateChannels)
        process.readyReadStandardOutput.connect(self._read_stdout)
        process.readyReadStandardError.connect(self._read_stderr)
        process.finished.connect(self._job_finished)
        process.errorOccurred.connect(self._process_error)
        executable = Path(sys.executable)
        if executable.name.lower() == "pythonw.exe" and executable.with_name("python.exe").exists():
            executable = executable.with_name("python.exe")
        process.setProgram(str(executable))
        process.setArguments([str(Path(__file__).with_name("clip_engine.py")), "--job", str(self.job_path)])
        env = QtCore.QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONIOENCODING", "utf-8")
        env.insert("PYTHONUNBUFFERED", "1")
        process.setProcessEnvironment(env)
        self.process = process
        self.controller.clips_busy = True
        for control in self._controls + self._mutation_controls:
            control.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.progress.setRange(0, 0)
        self._status(f"Starting {action}…")
        process.start()

    def _process_error(self, error):
        if error == QtCore.QProcess.FailedToStart:
            self._job_finished(-1, QtCore.QProcess.CrashExit)

    def _read_stdout(self):
        if not self.process:
            return
        self._stdout += bytes(self.process.readAllStandardOutput()).decode("utf-8", errors="replace")
        while "\n" in self._stdout:
            line, self._stdout = self._stdout.split("\n", 1)
            try:
                data = json.loads(line)
                self._status(data.get("message", line))
                progress = data.get("progress")
                if isinstance(progress, (float, int)) and math.isfinite(progress):
                    self.progress.setRange(0, 100)
                    self.progress.setValue(max(0, min(100, int(progress))))
            except (ValueError, AttributeError, TypeError):
                if line.strip():
                    self._status(line[-500:])
        self._stdout = self._stdout[-4000:]

    def _read_stderr(self):
        if self.process:
            self._stderr = (self._stderr + bytes(self.process.readAllStandardError()).decode("utf-8", errors="replace"))[-2000:]

    def _job_finished(self, code, exit_status):
        if self.process is None:
            return
        self._read_stdout()
        self._read_stderr()
        old_process = self.process
        self.process = None
        self.controller.clips_busy = False
        self.cancel_btn.setEnabled(False)
        for control in self._controls + self._mutation_controls:
            control.setEnabled(True)
        self.progress.setRange(0, 100)
        result = {}
        try:
            decoded = json.loads((self.job_path.parent / "result.json").read_text(encoding="utf-8"))
            if not isinstance(decoded, dict):
                raise ValueError("Job result must be an object")
            result = decoded
            project = None
            if result.get("project") and result.get("project_path"):
                from clip_engine import validate_project
                project = validate_project(result["project"])
            normal_exit = exit_status == QtCore.QProcess.NormalExit
            success = normal_exit and code == 0 and result.get("ok") is True
            raw_outputs = result.get("outputs", [])
            if not isinstance(raw_outputs, list) or any(not isinstance(path, str) for path in raw_outputs):
                raise ValueError("Job outputs must be a list of file paths")
            if any(not Path(path).is_file() for path in raw_outputs):
                raise ValueError("A job output file is missing")
            videos = [path for path in raw_outputs if Path(path).suffix.lower() == ".mp4"]
            failure = result.get("error") or "The job stopped without a completed result."
            if not normal_exit:
                failure = (f"The clipping worker crashed (exit code {code}). "
                           "Check its saved project before retrying.")
                if result.get("error"):
                    failure += f" Last recorded error: {str(result['error'])[:300]}"
            if success and self._job_action in ("preview", "export", "export_batch", "auto_clip"):
                if not videos:
                    success = False
                    failure = "The job receipt reported success but no finished video exists. Nothing was approved."
                else:
                    from clip_engine import verify_output_receipts
                    render_action = "preview" if self._job_action == "preview" else "export"
                    videos = verify_output_receipts(raw_outputs, render_action, project)
            if result.get("project_path"):
                from clip_engine import load_project
                self._set_project(load_project(result["project_path"]), result["project_path"])
            self.progress.setValue(100 if success else 0)
            if not success:
                self._status(failure)
                if str(result.get("error") or "").startswith("rights_conflict:"):
                    self._rights_decision(str(result["error"]))
            elif self._job_action == "preview" and videos:
                self._preview_path = videos[0]
                self._show_render(videos[0])
                self._status("Rendered preview ready. Watch it before approving the export.")
            elif self._job_action == "auto_clip":
                pipeline = (project or {}).get("pipeline", {})
                completed = pipeline.get("completed_count", 0)
                requested = pipeline.get("requested_count", self.auto_count.value())
                publication = pipeline.get("publication")
                if pipeline.get("state") != "complete":
                    success = False
                    failure = "The saved auto-clip run is not complete. Resume it after fixing the reported blocker."
                elif completed != len(videos):
                    success = False
                    failure = ("Auto-clip proof says "
                               f"{_p(completed, 'clip')} completed but "
                               f"{_p(len(videos), 'verified export')} exist.")
                elif not isinstance(publication, dict) or not isinstance(publication.get("results", []), list):
                    success = False
                    failure = "The saved auto-clip run has inconsistent publication state; no clips were approved."
                elif publication.get("requested") is True:
                    rows = [row for item in publication["results"] for row in item.get("destinations", [])]
                    uploaded = [row for row in rows if row.get("status") == "published"]
                    other = [row for row in rows if row.get("status") != "published"]
                    detail = ", ".join(_destination_label(row) for row in rows)
                    if rows and not other:
                        self._status(f"{completed} of {requested} event(s) exported and uploaded: {detail}")
                    else:
                        self._status(f"{completed} of {requested} event(s) exported locally; "
                                     f"{len(uploaded)} upload(s) confirmed, {len(other)} not published: {detail}")
                    self.tabs.setCurrentWidget(self.moments_tab)
                else:
                    self._status(f"{completed} of {requested} complete event(s) exported locally and technically checked. Nothing published.")
                    self.tabs.setCurrentWidget(self.moments_tab)
            elif self._job_action in ("export", "export_batch"):
                self._status(f"{len(videos)} local short(s) exported and technically checked. Nothing published.")
            elif self._job_action == "clip_preflight":
                readiness = (project or {}).get("preflight", {})
                if not isinstance(readiness, dict) or "ok" not in readiness:
                    success = False
                    failure = "The readiness job did not return a valid result."
                elif readiness["ok"]:
                    self._status("Readiness checks passed. You can start the local auto-clip.")
                else:
                    self._status("Readiness blocked: " + ", ".join(readiness.get("blockers", [])))
            elif self._job_action == "transcribe":
                self._status("Transcript saved. Open Moments to find excerpts; check names and numbers by ear.")
                self.tabs.setCurrentWidget(self.moments_tab)
            elif self._job_action in ("suggest", "review"):
                count = len(self.project.get("candidates", []))
                self._status(f"{count} candidate moment(s). Review the surrounding context; no virality prediction.")
                self.tabs.setCurrentWidget(self.moments_tab)
            else:
                self._status("Source imported. Transcribe it, or add a manual cut in Moments.")
        except Exception as exc:
            self.progress.setValue(0)
            if result.get("project_path"):
                try:
                    from clip_engine import load_project
                    self._set_project(load_project(result["project_path"]), result["project_path"])
                except Exception as reload_error:
                    self._status(f"Saved project also needs reopening: {reload_error}")
            self._status(f"No valid completed job receipt: {exc}. {self._stderr[-500:]}")
        old_process.deleteLater()
        self._update_enabled()

    def _rights_decision(self, message):
        """A saved consent record is only changed by an explicit owner decision."""
        from clip_engine import RIGHTS_CONFLICT
        detail = message[len(RIGHTS_CONFLICT) + 2:].split(" Choose rights_decision=")[0]
        box = QtWidgets.QMessageBox(self)
        box.setWindowTitle("This source already has a rights record")
        box.setText(detail)
        box.setInformativeText("Keeping the saved record leaves it untouched. Replacing it stores your new "
                               "record and keeps the previous one in the project.")
        keep = box.addButton("Keep the saved record", QtWidgets.QMessageBox.AcceptRole)
        replace = box.addButton("Replace it with my record", QtWidgets.QMessageBox.DestructiveRole)
        box.addButton(QtWidgets.QMessageBox.Cancel)
        box.exec()
        clicked = box.clickedButton()
        if clicked is keep:
            decision = "keep_saved"
        elif clicked is replace:
            decision = "update_saved"
        else:
            return
        self._start_job(self._job_action, {**self._job_params, "rights_decision": decision})

    def _cancel(self):
        if self.is_busy() and self.job_path:
            try:
                (self.job_path.parent / "cancel").touch()
                self._status("Cancel requested. Waiting for the active decoder/model step to stop safely.")
                self.cancel_btn.setEnabled(False)
            except OSError as exc:
                self._status(f"Could not request cancellation: {exc}")

    def _set_project(self, project, path):
        self._save_timer.stop()
        self.project = project
        self.project_path = str(path)
        self.candidate_id = ""
        self._preview_path = ""
        self._loading = True
        self.source_info.setText(f"{project['title']}\n{_seconds(project['duration'])} · {project['width']} × {project['height']} · " + ("source audio" if project.get("has_audio") else "no audio"))
        self.link_input.setText(project.get("url") or "")
        self.source_input.setText(project["source"])
        self.start.setMaximum(project["duration"])
        self.end.setMaximum(project["duration"])
        self.start.setValue(0)
        self.end.setValue(min(30, project["duration"]))
        self.title.clear()
        self.caption_table.setRowCount(0)
        self.export_approval.setChecked(False)
        self._populate_candidates()
        self.outputs.clear()
        resume_warning = ""
        try:
            from clip_engine import verify_output_receipts
        except ImportError:
            verify_output_receipts = None
        for record in project.get("exports", []):
            paths = record.get("files", [])
            try:
                if verify_output_receipts is None:
                    raise ValueError("receipt verifier unavailable")
                action = "preview" if record.get("status") == "preview" else "export_batch"
                for output in verify_output_receipts(paths, action, project):
                    item = QtWidgets.QListWidgetItem(Path(output).name)
                    item.setData(QtCore.Qt.UserRole, output)
                    self.outputs.addItem(item)
            except Exception as exc:
                _ne = len(project.get("exports", []))
                resume_warning = (_p(_ne, "saved export")
                                  + (" needs" if _ne == 1 else " need")
                                  + f" receipt review: {exc}")
        if resume_warning:
            self._status(resume_warning)
        if self.outputs.count() == 0:
            _ph = QtWidgets.QListWidgetItem(
                "no finished files from this project yet")
            _ph.setFlags(QtCore.Qt.NoItemFlags)
            self.outputs.addItem(_ph)
        self._fit_outputs()
        self._loading = False
        self._show_source()
        if self.candidates.count():
            self.candidates.setCurrentRow(0)
        self._update_enabled()

    def _fit_outputs(self):
        """Height for the exports list, from what it actually holds."""
        each = self.outputs.sizeHintForRow(0)
        if each <= 0:
            each = self.outputs.fontMetrics().height() + 10
        rows = max(1, min(self.outputs.count(), 5))
        self.outputs.setFixedHeight(
            rows * each + 2 * self.outputs.frameWidth() + 6)

    def _populate_candidates(self):
        self.candidates.clear()
        for candidate in self.project.get("candidates", []):
            edit = self.project.get("edits", {}).get(candidate["id"], {})
            title = edit.get("title") or candidate["title"]
            _line = (f"{_seconds(edit.get('start', candidate['start']))} – "
                     f"{_seconds(edit.get('end', candidate['end']))}\n{title}")
            if _needs_a_name(title):
                _line += "\n(not named yet — give it a real title in Finish)"
            item = QtWidgets.QListWidgetItem(_line)
            item.setData(QtCore.Qt.UserRole, candidate["id"])
            item.setFlags(item.flags() | QtCore.Qt.ItemIsUserCheckable)
            item.setCheckState(QtCore.Qt.Checked if edit.get("selected") else QtCore.Qt.Unchecked)
            self.candidates.addItem(item)

    def _caption_defaults(self, start, end):
        try:
            from clip_engine import caption_cues
            return caption_cues(self.project, start, end)
        except Exception:
            rows = []
            for segment in self.project.get("transcript", {}).get("segments", []):
                words = [w for w in segment.get("words", []) if float(w["end"]) > start and float(w["start"]) < end]
                if words:
                    group = words[:]
                    text = "".join(str(w.get("word", "")) for w in group).strip()
                    if text:
                        rows.append({"start": max(start, float(group[0]["start"])),
                            "end": min(end, float(group[-1]["end"])), "text": text})
                elif float(segment["end"]) > start and float(segment["start"]) < end:
                    rows.append({"start": max(start, float(segment["start"])),
                                 "end": min(end, float(segment["end"])), "text": segment["text"]})
            return rows

    def _select_candidate(self, current, previous=None):
        if self._loading or not current:
            return
        if not self._save_edit():
            previous_id = previous.data(QtCore.Qt.UserRole) if previous is not None else self.candidate_id
            self.candidates.blockSignals(True)
            try:
                for row in range(self.candidates.count()):
                    if self.candidates.item(row).data(QtCore.Qt.UserRole) == previous_id:
                        self.candidates.setCurrentRow(row)
                        break
            finally:
                self.candidates.blockSignals(False)
            return
        self.candidate_id = current.data(QtCore.Qt.UserRole)
        candidate = next(c for c in self.project["candidates"] if c["id"] == self.candidate_id)
        edit = {**candidate, **self.project.get("edits", {}).get(self.candidate_id, {})}
        self._loading = True
        self.title.setText(edit.get("title", candidate["title"]))
        self.start.setValue(edit["start"])
        self.end.setValue(edit["end"])
        self.layout_choice.setCurrentIndex(max(0, self.layout_choice.findData(edit.get("layout", "portrait-fit"))))
        self.crop_x.setValue(round(float(edit.get("crop_x", 0.5)) * 100))
        self.captions_on.setChecked(bool(edit.get("captions", True)))
        self._fill_captions(edit.get("caption_segments", self._caption_defaults(edit["start"], edit["end"])))
        self.reason.setText(candidate.get("reason", "Manual selection — review the full thought."))
        self.export_approval.setChecked(bool(edit.get("approved", False)))
        self._loading = False
        self._preview_path = ""
        self._check_captions()
        self._show_source()
        self.player.setPosition(round(edit["start"] * 1000))
        self._update_enabled()

    def _fill_captions(self, rows):
        self.caption_table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            for col, value in enumerate([f"{row['start']:.2f}", f"{row['end']:.2f}", row["text"]]):
                self.caption_table.setItem(row_index, col, QtWidgets.QTableWidgetItem(str(value)))
        self.caption_table.resizeRowsToContents()

    def _check_captions(self):
        if not self.project:
            return
        try:
            from clip_engine import validate_caption_proof
            edit = self._current_edit()
            proof = validate_caption_proof(self.project, edit["start"], edit["end"],
                                           edit["caption_segments"], edit["layout"], edit["font_size"])
            if proof["ok"]:
                self.caption_proof_label.setText(
                    f"PASS · {proof['coverage']:.1%} transcript coverage · {proof['max_cps']:.1f} max CPS · {proof['max_lines']} max lines")
            else:
                self.caption_proof_label.setText("CHECK · " + "; ".join(proof["issues"][:3]))
            self._status("Caption proof passed." if proof["ok"] else "Caption proof found issues; correct them before export.")
        except Exception as exc:
            self.caption_proof_label.setText(f"CHECK · {exc}")
            self._status(str(exc))

    def _current_edit(self):
        rows = []
        for index in range(self.caption_table.rowCount()):
            values = [self.caption_table.item(index, c).text() for c in range(3)]
            start, end = float(values[0]), float(values[1])
            if not math.isfinite(start) or not math.isfinite(end) or end <= start or start < 0:
                raise ValueError("Caption times must be finite and increasing.")
            if values[2].strip():
                rows.append({"start": start, "end": end, "text": values[2]})
        return {"candidate_id": self.candidate_id,
                "start": self.start.value(), "end": self.end.value(),
                "title": self.title.text().strip(), "layout": self.layout_choice.currentData(),
                "crop_x": self.crop_x.value() / 100, "captions": self.captions_on.isChecked(),
                "caption_segments": rows, "font_size": 48,
                "approved": self.export_approval.isChecked()}

    def _save_edit(self):
        self._save_timer.stop()
        if self.is_busy():
            return False
        if self._loading or not self.project or not self.candidate_id:
            return True
        try:
            from clip_engine import ClipError, save_project
            edit = self._current_edit()
            updated = copy.deepcopy(self.project)
            old = updated.setdefault("edits", {}).get(self.candidate_id, {})
            edit["selected"] = old.get("selected", False)
            updated["edits"][self.candidate_id] = edit
            path = str(save_project(updated))
            self.project = updated
            self.project_path = path
            return True
        except (ClipError, OSError, ValueError, TypeError, AttributeError) as exc:
            self._status(f"Edit not saved: {exc}")
            return False

    def _edit_changed(self, *args):
        if self._loading or self.is_busy():
            return
        self.export_approval.setChecked(False)
        self._preview_path = ""
        if self._playing_render:
            self._show_source()
        self._save_timer.start()
        self._update_enabled()

    def _boundary_changed(self, *args):
        if self._loading or not self.project:
            return
        self._edit_changed()
        duration = self.end.value() - self.start.value()
        self._fill_captions(self._caption_defaults(self.start.value(), self.end.value()))
        self._check_captions()
        self._status(f"Cut length: {duration:.2f}s. Captions rebuilt; listen to both boundaries and review every cue.")

    def _candidate_checked(self, item):
        if self._loading or self.is_busy() or not self.project:
            return
        if not self._save_edit():
            return
        cid = item.data(QtCore.Qt.UserRole)
        selected = item.checkState() == QtCore.Qt.Checked
        updated = copy.deepcopy(self.project)
        old = updated.setdefault("edits", {}).setdefault(cid, {})
        previous = old.get("selected", False)
        old["selected"] = selected
        try:
            from clip_engine import ClipError, save_project
            path = str(save_project(updated))
            self.project = updated
            self.project_path = path
        except (ClipError, OSError, ValueError) as exc:
            self._loading = True
            try:
                item.setCheckState(QtCore.Qt.Checked if previous else QtCore.Qt.Unchecked)
            finally:
                self._loading = False
            self._status(f"Selection not saved: {exc}")

    def _guess_title(self, start, end):
        """Name a hand-made cut after what is said inside it.

        "Untitled cut" passed every check the engine runs -- it only asks for a
        non-empty string -- so a clip could reach YouTube headed "Untitled cut".
        The transcript is already in the project; the first words of the window
        are a better name than a placeholder.
        """
        _words = []
        for _seg in (self.project or {}).get("transcript", {}).get("segments", []):
            for _w in _seg.get("words") or []:
                try:
                    if float(_w.get("end", 0)) >= start and float(_w.get("start", 0)) <= end:
                        _words.append(str(_w.get("word") or ""))
                except (TypeError, ValueError):
                    continue
        _text = re.sub(r"\s+", " ", " ".join(_words)).strip()
        if _text:
            return _text[:57] + "…" if len(_text) > 58 else _text
        return f"Manual cut {_seconds(int(start))} – {_seconds(int(end))}"

    def _add_manual(self):
        if not self.project or not self._save_edit():
            return
        start = 0 if self._playing_render else self.player.position() / 1000
        start = min(start, max(0, self.project["duration"] - 3))
        _end = min(self.project["duration"], start + 30)
        candidate = {"id": uuid.uuid4().hex, "title": self._guess_title(start, _end),
                     "start": start, "end": _end, "manual": True,
                     "reason": "Manual selection — listen for a complete opening and payoff."}
        updated = copy.deepcopy(self.project)
        updated.setdefault("candidates", []).append(candidate)
        try:
            from clip_engine import ClipError, save_project
            path = str(save_project(updated))
            self.project = updated
            self.project_path = path
        except (ClipError, OSError, ValueError) as exc:
            self._status(f"Manual cut not saved: {exc}")
            return
        self._loading = True
        self._populate_candidates()
        self._loading = False
        self.candidates.setCurrentRow(self.candidates.count() - 1)
        self.tabs.setCurrentWidget(self.finish_tab)

    def _remove_candidate(self):
        if not self.project or not self.candidate_id or not self._save_edit():
            return
        cid = self.candidate_id
        updated = copy.deepcopy(self.project)
        updated["candidates"] = [c for c in updated["candidates"] if c["id"] != cid]
        updated.setdefault("edits", {}).pop(cid, None)
        try:
            from clip_engine import ClipError, save_project
            path = save_project(updated)
            self._set_project(updated, path)
        except (ClipError, OSError, ValueError) as exc:
            self._status(f"Could not save removal: {exc}")

    def _add_caption(self):
        if not self.candidate_id:
            return
        self._loading = True
        index = self.caption_table.rowCount()
        self.caption_table.insertRow(index)
        for col, text in enumerate([f"{self.start.value():.2f}", f"{self.end.value():.2f}", "Edit caption"]):
            self.caption_table.setItem(index, col, QtWidgets.QTableWidgetItem(text))
        self._loading = False
        self._edit_changed()

    def _remove_caption(self):
        index = self.caption_table.currentRow()
        if index >= 0:
            self.caption_table.removeRow(index)
            self._edit_changed()

    def _seek_caption(self, row, column):
        try:
            position = float(self.caption_table.item(row, 0).text())
            self._show_source()
            self.player.setPosition(round(position * 1000))
        except (ValueError, AttributeError):
            pass

    def _set_boundary(self, field):
        if self.project and not self._playing_render:
            field.setValue(self.player.position() / 1000)

    def _show_source(self):
        if not self.project:
            return
        self.player.pause()
        url = QtCore.QUrl.fromLocalFile(self.project["source"])
        if self.player.source() != url:
            self.player.setSource(url)
        self._playing_render = False
        self.seek.setRange(0, round(self.project["duration"] * 1000))
        self.preview_label.setText("Source · original framing and captions")

    def _show_render(self, path):
        self.player.pause()
        self._playing_render = True
        self.player.setSource(QtCore.QUrl.fromLocalFile(path))
        self.seek.setRange(0, round((self.end.value() - self.start.value()) * 1000))
        self.preview_label.setText("Rendered edit · crop, captions and audio")

    def _play(self):
        if not self.project:
            return
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
        else:
            if not self._playing_render and self.candidate_id:
                position = self.player.position() / 1000
                if position < self.start.value() or position >= self.end.value():
                    self.player.setPosition(round(self.start.value() * 1000))
            self.player.play()

    def _frame_step(self, direction):
        if self.project:
            self.player.pause()
            step = round(1000 / max(1, float(self.project.get("fps") or 30)))
            self.player.setPosition(max(0, self.player.position() + direction * step))

    def _position_changed(self, position):
        if not self.seek.isSliderDown():
            self.seek.setValue(position)
        self.time_label.setText(_seconds(position / 1000))
        if (not self._playing_render and self.candidate_id and
                self.player.playbackState() == QMediaPlayer.PlayingState and
                position >= self.end.value() * 1000):
            self.player.pause()

    def _render_preview(self):
        if self.candidate_id:
            try:
                self._start_job("preview", {"project_path": self.project_path, "edit": self._current_edit()})
            except ValueError as exc:
                self._status(str(exc))

    def _export(self):
        if self.candidate_id and self.export_approval.isChecked():
            try:
                self._start_job("export", {"project_path": self.project_path, "edit": self._current_edit()})
            except ValueError as exc:
                self._status(str(exc))

    def _export_batch(self):
        if not self.project or not self._save_edit():
            return
        selected_ids = [candidate["id"] for candidate in self.project.get("candidates", [])
                        if self.project.get("edits", {}).get(candidate["id"], {}).get("selected")]
        edits = []
        for candidate_id in selected_ids:
            edit = self.project.get("edits", {}).get(candidate_id, {})
            if not edit.get("approved") or not edit.get("title") or "start" not in edit or "end" not in edit:
                self._status("Open and approve every checked cut in Finish before batch export.")
                return
            edits.append({**edit, "candidate_id": candidate_id, "selected": True})
        if not edits:
            self._status("Check the cuts you want in Moments first.")
            return
        self._start_job("export_batch", {"project_path": self.project_path, "edits": edits})

    def _open_output(self, item):
        path = item.data(QtCore.Qt.UserRole)
        if path and Path(path).is_file():
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path))

    def _publication_proof(self):
        exports = [row for row in (self.project or {}).get("exports", [])
                   if isinstance(row, dict) and row.get("status") == "exported"]
        if not exports:
            self._status("No finished export exists yet, so there is no upload proof to read.")
            return
        channel = self.channel_input.text().strip()
        if not channel:
            self._status("Enter the exact YouTube channel ID to read its upload proofs.")
            return
        import clip_publisher
        lines = []
        for row in exports[-10:]:
            video = str((row.get("files") or [""])[0])
            state = clip_publisher.status(video, channel)
            detail = f" {state['platform_id']}" if state["platform_id"] else ""
            reason = f" — {state['reason'][:90]}" if state["reason"] else ""
            lines.append(f"{Path(video).name}: {state['destination']} {state['status']}{detail}{reason}")
        self._status("Upload proofs · " + " | ".join(lines))

    def _update_visibility(self):
        if not hasattr(self, "transport"):
            return
        loaded = self.project is not None
        self.transport.setVisible(loaded)
        self.preview_hint.setVisible(not loaded)

    def _update_enabled(self, *args):
        if not hasattr(self, "export_btn"):
            return
        self._update_visibility()
        if self.is_busy():
            return
        loaded = self.project is not None
        selected = bool(self.candidate_id)
        transcript = bool(loaded and self.project.get("transcript", {}).get("segments"))
        self.transcribe_btn.setEnabled(bool(loaded and self.project.get("has_audio")))
        self.suggest_btn.setEnabled(transcript)
        self.review_btn.setEnabled(bool(loaded and self.project.get("candidates")))
        self.manual_btn.setEnabled(loaded)
        self.remove_btn.setEnabled(selected)
        self.finish_tab.setEnabled(selected)
        self.preview_btn.setEnabled(selected)
        self.export_btn.setEnabled(selected and self.export_approval.isChecked())
        self.batch_btn.setEnabled(bool(loaded and self.project.get("candidates")))
        self.resume_btn.setEnabled(loaded)
        self.publish_check.setEnabled(loaded)
        self.crop_x.setEnabled(self.layout_choice.currentData() == "portrait-crop")
        self.play_btn.setEnabled(loaded)
        cues = any(self.caption_table.item(row, 2) is not None and self.caption_table.item(row, 2).text().strip()
                   for row in range(self.caption_table.rowCount()))
        if not cues and self.captions_on.isChecked():
            self.captions_on.blockSignals(True)
            self.captions_on.setChecked(False)
            self.captions_on.blockSignals(False)
        if self.project is not None and self.candidate_id and \
                _needs_a_name(self.title.text()):
            self.title_hint.setText(
                "This cut has no name yet. Type the title it should carry; "
                "the export door stays shut until it does.")
        else:
            self.title_hint.setText("")
        self.captions_on.setEnabled(cues)
        self.captions_on.setText("Burn captions into the video" if cues else
                                 "Burn captions into the video (no caption text yet)")

    def prepare_close(self):
        if self.is_busy():
            self._cancel()
            self._status("Stopping the clipping job safely. Close the window again after it stops.")
            return False
        self.player.stop()
        # A rejected edit must never trap the window; _save_edit already reported the reason.
        self._save_edit()
        return True
