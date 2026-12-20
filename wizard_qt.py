"""JOJO Studio -- Qt first-run wizard.

A faithful port of first_run.open_setup's *window* onto a QDialog. Every
decision the wizard makes -- which steps are required, whether a key works,
whether to open at all, the deferred fingerprint, the .env writes -- is reused
from first_run unchanged. This file only draws and clicks; it invents no
setup logic, so the Qt app and the Tk app can never disagree about whether a
buyer is "set up".

first_run imports customtkinter only inside its open_setup(), so importing it
here pulls in no Tk -- the pure helpers (STEPS, CHECKS, probes, _save, net_ok,
_record, setup_needed) are safe to call from a Qt process.
"""
import threading
from pathlib import Path

import theme as T
import first_run as FR
from app_qt import Badge, ghost_btn, primary_btn, field_label, subtitle
from PySide6 import QtCore, QtGui, QtWidgets


class SetupWizard(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Set up JOJO")
        self.setModal(True)
        self.setMinimumWidth(560)
        self._i = 0
        self._pills = {}
        self._entries = {}

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(T.S_24, T.S_20, T.S_24, T.S_20)
        root.setSpacing(T.S_12)

        head = QtWidgets.QHBoxLayout()
        self.kicker = QtWidgets.QLabel("")
        self.kicker.setObjectName("Eyebrow")
        self.bar = QtWidgets.QProgressBar()
        self.bar.setFixedWidth(150)
        self.bar.setTextVisible(False)
        self.btn_sop = ghost_btn("How to get a key")
        self.btn_sop.clicked.connect(self._open_sop)
        head.addWidget(self.kicker)
        head.addStretch(1)
        head.addWidget(self.btn_sop)
        head.addWidget(self.bar)
        root.addLayout(head)

        self.title = QtWidgets.QLabel("")
        self.title.setObjectName("PageTitle")
        self.why = subtitle("")
        self.where = subtitle("")
        root.addWidget(self.title)
        root.addWidget(self.why)
        root.addWidget(self.where)

        card = QtWidgets.QFrame()
        card.setProperty("card", "true")
        self.card_lay = QtWidgets.QVBoxLayout(card)
        self.card_lay.setContentsMargins(T.S_20, T.S_20, T.S_20, T.S_20)
        self.card_lay.setSpacing(T.S_12)
        self.host_lay = QtWidgets.QVBoxLayout()
        self.host_lay.setSpacing(T.S_8)
        self.card_lay.addLayout(self.host_lay)
        self.note = QtWidgets.QLabel("")
        self.note.setProperty("muted", "true")
        self.note.setWordWrap(True)
        self.card_lay.addWidget(self.note)
        root.addWidget(card, 1)

        foot = QtWidgets.QHBoxLayout()
        self.btn_back = ghost_btn("Back")
        self.btn_back.clicked.connect(self._back)
        self.btn_later = ghost_btn("Finish later")
        self.btn_later.clicked.connect(self._later)
        self.btn_next = primary_btn("Next")
        self.btn_next.clicked.connect(self._next)
        foot.addWidget(self.btn_back)
        foot.addStretch(1)
        foot.addWidget(self.btn_later)
        foot.addWidget(self.btn_next)
        root.addLayout(foot)

        self._draw()

    # -- helpers --------------------------------------------------------
    def _say(self, text, kind="muted"):
        col = {"ok": T.SUCCESS, "bad": T.DANGER, "muted": T.MUTED}[kind]
        self.note.setStyleSheet(f"color:{col};background:transparent;")
        self.note.setText(str(text))

    def _pill(self, key, state, detail=""):
        p = self._pills.get(key)
        if p is None:
            return
        txt = {True: "works", False: "no", None: "not set"}[state]
        p.set({True: "ok", False: "bad", None: "neutral"}[state], txt)
        p._detail = detail

    def _clear_host(self):
        while self.host_lay.count():
            it = self.host_lay.takeAt(0)
            w = it.widget()
            if w:
                w.deleteLater()
            elif it.layout():
                sub = it.layout()
                while sub.count():
                    s = sub.takeAt(0)
                    if s.widget():
                        s.widget().deleteLater()

    def _check_key(self, key, quiet=False):
        label, fn = FR.CHECKS[key]
        e = self._entries.get(key)
        val = (e.text().strip() if e else FR._env(key))
        FR._save(key, val)
        if not val:
            self._pill(key, None)
            if not quiet:
                self._say(f"No {label.lower()} entered - leave it if you do "
                          f"not need it.", "muted")
            return None
        if not quiet:
            self._say(f"Checking {label}...", "muted")
        try:
            state, detail = fn()
        except Exception as ex:  # noqa: BLE001
            state, detail = False, str(ex)
        self._pill(key, state, detail)
        if not quiet:
            self._say(detail, "ok" if state is True else
                      ("bad" if state is False else "muted"))
        return state

    def _test_all(self, step):
        for k in (step.get("keys") or []):
            self._check_key(k, quiet=True)
        try:
            ok, detail = step["probe"]()
        except Exception as e:  # noqa: BLE001
            ok, detail = False, str(e)
        self._say(detail, "ok" if ok else "bad")
        if ok:
            FR._mark(step["id"], "pass", detail)

    # -- step drawing ---------------------------------------------------
    def _draw(self):
        self._pills.clear()
        self._entries.clear()
        self._clear_host()
        step = FR.STEPS[self._i]
        self.kicker.setText(f"SETTING UP   STEP {self._i + 1} OF {len(FR.STEPS)}")
        self.bar.setValue(int((self._i + 1) / len(FR.STEPS) * 100))
        self.title.setText(step["title"])
        self.why.setText(step["why"])
        self.where.setText(step.get("hint", ""))
        self._say("", "muted")

        for k in (step.get("keys") or []):
            label = FR.CHECKS[k][0]
            row = QtWidgets.QHBoxLayout()
            row.addWidget(field_label(label))
            pill = Badge("not set", "neutral")
            self._pills[k] = pill
            eye = QtWidgets.QPushButton("show")
            eye.setProperty("link", "true")
            eye.setCursor(QtCore.Qt.PointingHandCursor)
            row.addStretch(1)
            row.addWidget(eye)
            row.addWidget(pill)
            self.host_lay.addLayout(row)
            e = QtWidgets.QLineEdit()
            e.setEchoMode(QtWidgets.QLineEdit.Password)
            e.setText(FR._env(k))
            e.editingFinished.connect(lambda _k=k: self._check_key(_k))
            eye.clicked.connect(
                lambda _c, _e=e, _b=eye: self._toggle_eye(_e, _b))
            self._entries[k] = e
            self.host_lay.addWidget(e)

        if step.get("keys"):
            b = primary_btn("Check they work")
            b.clicked.connect(lambda _c, s=step: self._test_all(s))
            self.host_lay.addWidget(b)

        if step.get("action") == "youtube":
            self._youtube(step)

        try:
            ok, detail = step["probe"]()
        except Exception:  # noqa: BLE001
            ok, detail = False, ""
        if not FR.net_ok():
            self._say(FR.OFFLINE, "bad")
        elif ok:
            self._say(detail, "ok")
            for k in (step.get("keys") or []):
                self._pill(k, True, detail)

        self.btn_back.setEnabled(self._i > 0)
        self.btn_next.setText("Done" if self._i == len(FR.STEPS) - 1 else "Next")

    def _toggle_eye(self, e, b):
        hidden = e.echoMode() == QtWidgets.QLineEdit.Password
        e.setEchoMode(QtWidgets.QLineEdit.Normal if hidden
                      else QtWidgets.QLineEdit.Password)
        b.setText("hide" if hidden else "show")

    def _youtube(self, step):
        b1 = ghost_btn("Choose the Google file you downloaded")
        b1.clicked.connect(lambda _c, s=step: self._pick(s))
        b2 = primary_btn("Connect my channel")
        b2.clicked.connect(lambda _c, s=step: self._connect(s))
        b3 = ghost_btn("I already connected - check again")
        b3.clicked.connect(lambda _c, s=step: self._recheck(s))
        for b in (b1, b2, b3):
            self.host_lay.addWidget(b)

    def _pick(self, step):
        src, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Pick the JSON you downloaded from Google", "",
            "JSON files (*.json);;All files (*.*)")
        if not src:
            return
        try:
            from upload_engine import import_secrets
            import_secrets(src)
            self._say("Got it. Now press Connect and choose your channel.",
                      "muted")
        except Exception as e:  # noqa: BLE001
            self._say(f"That file did not look right: {e}", "bad")

    def _connect(self, step):
        if not FR.net_ok(force=True):
            self._say(FR.OFFLINE, "bad")
            return
        self._say("Opening a browser tab - pick your channel and allow access.",
                  "muted")

        def _work():
            try:
                from upload_engine import get_credentials
                # The one other door with a person in front of it: this button is
                # labelled Connect, so it is allowed to open the browser.
                get_credentials(timeout=120, force_browser=True)
                ok, detail = FR.probe_youtube()
            except Exception as e:  # noqa: BLE001
                ok, detail = False, str(e)
            if ok:
                FR._mark(step["id"], "pass", detail)
            self._result.done.emit(ok, detail)
        if getattr(self, "_result", None) is None:
            self._result = _Result()
            self._result.done.connect(
                lambda ok, d: self._say(d, "ok" if ok else "bad"))
        threading.Thread(target=_work, daemon=True).start()

    def _recheck(self, step):
        try:
            ok, detail = step["probe"]()
        except Exception as e:  # noqa: BLE001
            ok, detail = False, str(e)
        self._say(detail, "ok" if ok else "bad")
        if ok:
            FR._mark(step["id"], "pass", detail)

    # -- navigation -----------------------------------------------------
    def _back(self):
        if self._i > 0:
            self._i -= 1
            self._draw()

    def _next(self):
        step = FR.STEPS[self._i]
        try:
            ok, detail = step["probe"]()
        except Exception as e:  # noqa: BLE001
            ok, detail = False, str(e)
        if self._i < len(FR.STEPS) - 1:
            if ok:
                FR._mark(step["id"], "pass", detail)
            self._i += 1
            self._draw()
            return
        if ok:
            from datetime import datetime
            FR._record(done=datetime.now().isoformat(timespec="seconds"),
                       deferred="")
            self._say("You are set. JOJO will write, cut and render on this "
                      "account.", "ok")
            QtCore.QTimer.singleShot(1400, self.accept)
            return
        pending = FR.pending_steps()
        if not pending:
            from datetime import datetime
            FR._record(done=datetime.now().isoformat(timespec="seconds"),
                       deferred="")
            self.accept()
            return
        FR._record(deferred=FR._fingerprint(pending))
        self._say(f"{step['title']} is not working yet: {detail}", "bad")

    def _later(self):
        req = [s for s in FR.STEPS if s.get("required")]
        if req:
            FR._record(deferred=FR._fingerprint(req))
        self.reject()

    def _open_sop(self):
        try:
            import webbrowser
            doc = Path(FR.__file__).resolve().parent / "docs" / "KEYS_SOP.html"
            if doc.exists():
                webbrowser.open(doc.as_uri())
            else:
                self._say("The key guide is missing from this copy: "
                          "docs/KEYS_SOP.html", "bad")
        except Exception:  # noqa: BLE001
            pass


class _Result(QtCore.QObject):
    """A real signal so the browser-connect thread hands its result back to
    the GUI thread -- a worker thread must not touch widgets directly."""
    done = QtCore.Signal(bool, str)


def maybe_open(parent):
    """Qt equivalent of first_run.maybe_open: open only on a copy that truly
    cannot ship, and never block the window."""
    try:
        if not FR.setup_needed():
            return None
        w = SetupWizard(parent)
        w.show()
        return w
    except Exception:  # noqa: BLE001
        return None
