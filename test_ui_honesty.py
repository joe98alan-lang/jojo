"""Nothing on screen is allowed to speak the interpreter's language.

The owner's verdict on the interface was "OUR INTERFACE IS ABSOLUTE GARBAGE" and
then "i want a real product interface". A product interface does not print the
word None where a count should be, does not print "{0} rows across {1}" with a
brace left in it, and does not put a row on screen whose value is the string
"nan". Those are not cosmetic: each one tells the owner the machine is showing
him its internals, which is exactly the feeling the rest of the polish was
supposed to remove.

This file boots the real Qt shell offscreen, walks every page in NAV, gathers
the text of every label that is actually laid out, and fails on:

  * a literal None / nan / NULL token anywhere a value should be;
  * an unformatted placeholder ("{", "}", "%s", "$!", "<placeholder");
  * doubled punctuation and a space before a comma/period (the flattened
    description class: "soap .flattened", "tips  Subscribe");
  * a row that renders as a bare key with no value at all.

Every rule has a plant: a label with the defect is injected into a live page and
must be caught by the same scan, so a scan that quietly stopped working cannot
pass this file.

Offline: QT_QPA_PLATFORM=offscreen, a temp state dir, no network, no render.
"""
import os
import json
import pathlib
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["JOJO_TEST"] = "1"
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from PySide6 import QtCore, QtWidgets  # noqa: E402
from shiboken6 import delete as delete_qt  # noqa: E402

import app_qt as A  # noqa: E402
import controller_qt as C  # noqa: E402

# What a value-slot failure looks like once it reaches the screen.
_BAD = [
    # "None of the files left a gate report" is English the owner wrote; the
    # defect is the interpreter's word sitting in a value slot. A None is only
    # a defect when it is not the subject of a sentence.
    ("a literal None", re.compile(r"(?<![A-Za-z])None(?![A-Za-z])(?! of\b)")),
    ("a literal nan", re.compile(r"(?<![A-Za-z0-9_])nan(?![A-Za-z0-9_])")),
    ("the word NULL", re.compile(r"(?<![A-Za-z])NULL(?![A-Za-z])")),
    ("an unfilled placeholder", re.compile(r"[{}]|%s|<placeholder", re.I)),
    ("a repr dict/list", re.compile(r"^\s*[\{\[]", re.M)),
    # "..." is honest progress copy. A doubled mark that is not an ellipsis, a
    # stranded space before a comma, and a space before a full stop that ends
    # the line ("Stored in .env" is a filename, "shipped .Follow" is not) are
    # the flattening class the re-titled description showed.
    ("doubled punctuation",
     re.compile(r"(?<!\.)[,.!?]{2,}(?!\.)|,,|\s,|\s\.(?=\s|$)"
                r"|(?<=[A-Za-z]{2}\.)[A-Z]")),
    ("a double space", re.compile(r"\S  +\S")),
    ("a stranded arrow", re.compile(r"->|=>")),
]


def scan(text):
    """[(rule, text)] for every honesty defect in one label."""
    t = str(text or "")
    # "Checking saved credentials..." is honest progress copy. Removing the
    # ellipsis first keeps the doubled-mark rule about real damage.
    t = t.replace("...", "\u2026")
    return [(name, t) for name, rx in _BAD if rx.search(t)]


class UiHonestyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="jojo-ui-honesty-")
        cls.app = A.build_app()
        # The worst case on purpose: every numeric read, every path, every
        # verdict the controller can hand a page is missing. A page that only
        # looks honest when the shelf is full is not honest.
        cls.patches = [
            patch.object(C, "OUTPUT_DIR",
                         pathlib.Path(cls.tmp.name) / "output"),
            patch.object(C, "SETTINGS_FILE",
                         pathlib.Path(cls.tmp.name) / "app_settings.json"),
            patch.object(C, "get_stats", return_value=(None, None, None, None)),
            patch.object(C.Controller, "stats", return_value=(None, None, 0, 0)),
            patch.object(C.Controller, "load_voices", return_value=[]),
            patch.object(C.Controller, "restore_settings", return_value={}),
            patch.object(C.Controller, "load_reels_creds",
                         return_value=(None, None)),
            patch.object(C.Controller, "probe_accounts", return_value=None),
            patch.object(C.Controller, "finished_videos", return_value=[]),
            patch.object(C.Controller, "today_plan",
                         return_value={"rows": None, "lanes": None,
                                       "kind": None, "why": None}),
            patch.object(C.Controller, "shift_lock_age", return_value=None),
            patch.object(C.Controller, "shift_running", return_value=False),
            patch.object(A.CreatePage, "_warm_preview", return_value=None),
            patch.object(A.SettingsPage, "_probe_accounts", return_value=None),
            patch.object(A.SettingsPage, "_refresh_counts", return_value=None),
        ]
        for p in cls.patches:
            p.start()
        cls.controller = C.Controller()
        cls.controller._timer.stop()
        cls.studio = A.Studio(cls.controller)
        # A window that was never shown has no visible children, and a walk of
        # invisible widgets passes every honesty check by seeing nothing. That
        # is the false pass this file exists to prevent, so the shell is mapped
        # on screen (offscreen platform: no pixels, same layout) before it is
        # read.
        cls.studio.resize(1240, 848)
        cls.studio.show()
        for _ in range(6):
            cls.app.processEvents()

    @classmethod
    def tearDownClass(cls):
        cls.studio.close()
        delete_qt(cls.studio)
        delete_qt(cls.controller)
        cls.app.processEvents()
        for p in reversed(cls.patches):
            p.stop()
        cls.tmp.cleanup()

    def settle(self):
        for _ in range(5):
            self.app.processEvents()
            QtCore.QThread.msleep(25)

    def _labels(self, root):
        out = []
        for w in root.findChildren(QtWidgets.QLabel):
            try:
                if not w.isVisible() or not w.text().strip():
                    continue
            except RuntimeError:  # pragma: no cover
                continue
            out.append((w.objectName() or w.metaObject().className(),
                        w.text()))
        return out

    def test_planted_defects_are_caught(self):
        """A detector that cannot fire is decoration."""
        for probe in ("None", "None at 11:20", "None uploaded, 0 on disk",
                      "uploads: nan", "{0} rows",
                      "The $0.50 soap bar.Flips for $15",
                      "tips  Subscribe", "line ,with a comma",
                      "value -> other", "0:00 None"):
            self.assertTrue(scan(probe), f"the scan missed {probe!r}")
        for clean in ("3 rendered, 1 queued", "idle, ready for a shift",
                      "12 finished files on disk.", "0:00 The party left",
                      "under $80", "\u2014", "The $0.50 soap bar.",
                      "None of the files left a gate report here.",
                      "Checking saved credentials...",
                      "Stored in .env on this computer."):
            self.assertEqual([], scan(clean), f"false positive: {clean!r}")

    def _page(self, index):
        return self.studio._stack.widget(index)

    def test_planted_label_on_a_live_page_is_found(self):
        page = self._page(0)
        self.assertIsNotNone(page, "the shell has no page stack to walk")
        dirty = QtWidgets.QLabel("uploaded: None")
        lay = page.layout()
        lay.addWidget(dirty)
        try:
            self.studio._go(0, A.NAV[0][1])
            self.settle()
            found = [t for _n, t in self._labels(page) if scan(t)]
            self.assertTrue(found,
                            "the walk did not see a label it should see")
        finally:
            lay.removeWidget(dirty)
            delete_qt(dirty)

    def test_every_page_is_clean_of_interpreter_text(self):
        offenders = {}
        counts = {}
        for index, entry in enumerate(A.NAV):
            key = entry[1]
            self.studio._go(index, key)
            self.settle()
            page = self._page(index)
            rows = self._labels(page)
            counts[key] = len(rows)
            for name, text in rows:
                hits = scan(text)
                if hits:
                    offenders.setdefault(key, []).extend(
                        f"{name}: {t[:70]!r} ({rule})" for rule, t in hits)
        # Blind-spot guard: the walk must actually have read the shell. A page
        # that yields two labels means the walk lost the tree, and an empty
        # offender list would then be a pass bought with nothing.
        thin = {k: v for k, v in counts.items() if v < 8}
        self.assertEqual({}, thin,
                         f"the walk read too little to be evidence: {thin}")
        flat = [f"{k} -> {v}" for k, vv in offenders.items() for v in vv]
        self.assertEqual([], flat[:12],
                         f"{len(flat)} labels speak internals")

    def test_empty_shelf_pages_say_something_a_human_wrote(self):
        """An empty state is a sentence, not a blank card or a count of zero."""
        seen = []
        for index, entry in enumerate(A.NAV):
            key = entry[1]
            self.studio._go(index, key)
            self.settle()
            page = self._page(index)
            texts = [t.strip() for _n, t in self._labels(page)]
            seen.append((key, len(texts)))
            self.assertGreater(len(texts), 2, f"{key} renders no copy at all")
        self.assertGreaterEqual(len(seen), len(A.NAV))


    def test_front_page_leads_with_results_not_machinery(self):
        """The door answers "what shipped, where is it, how is it doing".

        Measured 2026-12-16: the page opened on a stage list under the heading
        "What happens when you press it" and a 220-pixel console, while the
        shipped links lived in one stdout line that scrolled off and the
        Instagram permalink sat unread in a sidecar. The owner's law is that
        this is a product, so the first card names the work that left the
        machine, the machinery opens on a click -- and opens itself the moment
        a run is live, so hiding it never means losing the trail.
        """
        page = self._page(0)
        self.studio._go(0, A.NAV[0][1])
        self.settle()
        titles = [w.text() for w in page.findChildren(QtWidgets.QLabel)
                  if w.objectName() == "CardTitle"]
        self.assertGreaterEqual(len(titles), 3, f"cards missing: {titles}")
        self.assertEqual(["What shipped", "Needs you", "Today's pick"],
                         titles[:3], f"the page still opens on: {titles[:3]}")
        # isVisibleTo, not isVisible: every page in the stack stays mapped, so
        # a plain isVisible() answers "is the shell on this page" and would pass
        # the hidden-at-rest check from any other page.
        self.assertFalse(page.log.isVisibleTo(page),
                         "the console is on the front page again")
        self.assertFalse(page.btn_stop.isVisibleTo(page),
                         "a Stop button at rest advertises a run that is not "
                         "happening")
        page._on_busy(True)
        self.settle()
        self.assertTrue(page.log.isVisibleTo(page),
                        "a live run left its own log hidden")
        self.assertTrue(page.btn_stop.isVisibleTo(page),
                        "a live run has no way to stop it")
        page._on_busy(False)
        page.btn_stop.setVisible(False)

    def test_shipped_card_opens_the_addresses_the_machine_filed(self):
        """A ship row is only as good as the link behind it, and the link is
        only true if it came off the disk. Nothing here invents a URL."""
        out = pathlib.Path(self.tmp.name) / "output"
        out.mkdir(parents=True, exist_ok=True)
        vid = "PLANTED123"
        clip = out / "planted_ship_final.mp4"
        clip.write_bytes(b"0" * (3 * 1024 * 1024))
        (out / ".uploads.json").write_text(json.dumps([
            {"id": vid, "title": "Planted shipped video",
             "time": "2026-12-16T22:55", "privacy": "public",
             "file": clip.name, "run_id": "planted_ship_20261216_223605"},
            {"id": "GONE404", "title": "Row whose file was deleted",
             "time": "2026-12-16T20:00", "privacy": "public",
             "file": "no_longer_here_final.mp4"},
        ]), encoding="utf-8")
        link = "https://www.instagram.com/reel/PLANTED/"
        (out / (clip.name + ".meta.json")).write_text(json.dumps(
            {"instagram": {"permalink": link, "media_id": "123"}}),
            encoding="utf-8")
        page = self._page(0)
        try:
            page.ctrl.last_output = ""
            page.refresh()
            self.settle()
            self.assertEqual("Planted shipped video", page.last_title.text())
            self.assertEqual(link, page._last_ig)
            self.assertTrue(page.btn_ig.isEnabled(),
                            "a filed permalink with no button is the same "
                            "answer the console used to give")
            self.assertTrue(page.btn_upload.isEnabled())
            texts = " | ".join(t for _n, t in self._labels(page))
            self.assertNotIn("GONE404", texts,
                             "a row whose file no longer plays is listed as "
                             "something he can still open")
            self.assertIn("PLANTED123", texts)
        finally:
            (out / ".uploads.json").unlink()
            (out / (clip.name + ".meta.json")).unlink()
            clip.unlink()
            page.refresh()
            self.settle()
            self.assertEqual("Nothing shipped yet", page.last_title.text())
            self.assertFalse(page.btn_ig.isEnabled())

    def test_counts_that_were_never_measured_are_never_printed_as_zero(self):
        """4 views is a number; an unread pulse is not 0 views."""
        page = self._page(0)
        self.assertEqual("views unknown", page.pulse_badge.text())
        out = pathlib.Path(self.tmp.name) / "output"
        out.mkdir(parents=True, exist_ok=True)
        (out / ".views_pulse.json").write_text(json.dumps(
            {"views": 0, "window": "7d", "lag": False, "ok": True,
             "at": "2026-12-16T23:05"}), encoding="utf-8")
        try:
            page.refresh()
            self.settle()
            self.assertEqual("0 views · 7d", page.pulse_badge.text())
            self.assertEqual("warn", page.pulse_badge.property("badge"))
        finally:
            (out / ".views_pulse.json").unlink()
            page.refresh()


    def test_the_instagram_row_cannot_call_a_blocked_lane_clean(self):
        """Two rows on one screen must not disagree about the same queue.

        Measured 2026-12-18 on his own front page: Machine health read
        "posting clean" while Needs you, four lines above it, read "Instagram is
        holding 6 posts it could not send, oldest from 2026-09-14". The health
        row counted the last probe and the backlog is a queue fact, so the two
        cards were answering different questions and only one of them was true.
        """
        out = pathlib.Path(self.tmp.name) / "output"
        out.mkdir(parents=True, exist_ok=True)
        q = out / C.REELS_QUEUE
        h = out / C.REELS_HEALTH
        self.assertEqual("not probed yet", C.reels_health_text())
        h.write_text(json.dumps({"fails": 0, "at": "2026-12-18T02:00"}),
                     encoding="utf-8")
        self.assertIn("clean", C.reels_health_text())
        q.write_text(json.dumps([
            {"video": str(out / "sept_one.mp4"), "time": "2026-09-14T08:00:00"},
            {"video": str(out / "sept_two.mp4"), "time": "2026-09-15T08:00:00"},
        ]), encoding="utf-8")
        try:
            _row = C.reels_health_text()
            self.assertNotIn("clean", _row, _row)
            self.assertTrue(_row.startswith("2 held"), _row)
            _card = [r for r in C.waiting_rows()
                     if "Instagram is holding" in r.get("text", "")]
            self.assertEqual(1, len(_card), str(_card))
            _n_card = int(_card[0]["text"].split("holding")[1].strip().split()[0])
            self.assertEqual(2, _n_card, _card[0]["text"])
            page = self._page(0)
            page.refresh()
            self.settle()
            self.assertNotIn("clean", page.machine["reels"].text())
            self.assertEqual(_row, page.machine["reels"].text())
        finally:
            q.unlink()
            h.unlink()

    def test_the_mistake_budget_row_does_not_deny_its_own_number(self):
        """"clear" and "1 used" cannot share a sentence.

        Measured 2026-12-18: the row read "Bulk lanes | clear · 1 of 3 defects
        used" -- a label for a page this app does not have, and a verdict that
        contradicted the count printed next to it.
        """
        page = self._page(0)
        page.refresh()
        self.settle()
        keys = [w.text() for w in page.findChildren(QtWidgets.QLabel)]
        self.assertIn("Mistake budget", keys)
        self.assertNotIn("Bulk lanes", keys)
        _v = page.machine["budget"].text()
        self.assertNotIn("clear", _v)
        self.assertTrue(_v.endswith("used") or _v in ("paused", "not measured"),
                        _v)


    def test_the_rail_cannot_promise_a_film_the_queue_voided(self):
        """"Next up" is a promise about the lane, not about the topic string.

        Measured 2026-12-18: the sidebar read "Next up: Travel · 10 AMAZING
        Travel Finds" while Needs you, on the same screen, said 0 ready to air --
        the film that topic produced is voided in the ship queue and the plan
        never reads the queue.
        """
        _plan = {"topic": "10 AMAZING Travel Finds", "lane": "Travel"}
        with patch.object(C, "held_films", return_value=[
                {"base": "10_AMAZING_Travel_Finds_20261218_000709",
                 "void": "voided-promise", "gate": "PASS", "path": "x.mp4"}]):
            self.assertEqual("held by you", C.plan_hold_note(_plan))
        with patch.object(C, "held_films", return_value=[
                {"base": "10_AMAZING_Travel_Finds_20261218_000709",
                 "void": "", "gate": "PASS", "path": "x.mp4"}]):
            self.assertEqual("", C.plan_hold_note(_plan))
        with patch.object(C, "held_films", return_value=[]):
            self.assertEqual("", C.plan_hold_note(_plan))
        self.assertEqual("", C.plan_hold_note({"topic": ""}))
        self.assertNotIn("held by you", self.studio._side_next.text())


    def test_the_void_pile_is_named_on_screen_without_pressing_publish(self):
        """Owner law 2026-12-18: "ship IG, never void YT quietly".

        Measured: the only way he learned a film was off the lane was to press
        publish and read the receipt, while the queued tile said "waiting to
        ship" about films that would never ship. The pile now has a standing
        place, and it says who is holding it -- his call or the machine's.
        """
        out = pathlib.Path(self.tmp.name) / "vpile"
        out.mkdir(parents=True, exist_ok=True)
        rows = [
            {"file": "C:\\x\\mine_final.mp4", "title": "Films he pulled",
             "status": "voided-visual", "voided_at": "2026-12-17T03:05:00",
             "hold_reason": "owner-proof: cut 1 binds the wrong shot"},
            {"file": "C:\\x\\door_final.mp4", "title": "Refused by the door",
             "status": "voided-unfit", "voided_at": "2026-12-18T02:00:00",
             "hold_reason": "refused at the ship door: tags empty"},
            {"file": "C:\\x\\go_final.mp4", "title": "Still an order",
             "status": "queued"}]
        (out / ".ship_queue.jsonl").write_text(
            "\n".join(json.dumps(r) for r in rows), encoding="utf-8")
        with patch.object(C, "OUTPUT_DIR", out):
            pile = C.void_pile()
            self.assertEqual(["Refused by the door", "Films he pulled"],
                             [p["title"] for p in pile])
            self.assertEqual({"door", "owner"}, {p["kind"] for p in pile})
            self.assertEqual([True, False], [p["re_earnable"] for p in pile])
            self.assertIn("tags empty", pile[0]["reason"])
            line = C.void_pile_line()
            self.assertIn("off the YouTube lane: 2", line)
            self.assertIn("1 waiting on you", line)
            self.assertIn("1 the machine re-earns", line)
            self.assertNotIn("Still an order", line)
            page = next((w for i in range(self.studio._stack.count())
                         for w in [self.studio._stack.widget(i)]
                         if getattr(w, "tiles", None)
                         and "queued" in w.tiles), None)
            self.assertIsNotNone(page, "no page owns the Queued tile")
            page.refresh()
            self.settle()
            self.assertIn("off the YouTube lane",
                          page.tiles["queued"].note.text())
        with patch.object(C, "OUTPUT_DIR", pathlib.Path(self.tmp.name) / "none"):
            self.assertEqual([], C.void_pile())
            self.assertEqual("", C.void_pile_line())


    def test_an_abandoned_film_stays_off_the_publish_lane(self):
        """Working the pile must not mean forgetting the reason.

        A void that exhausted its re-reads becomes "abandoned", which is a
        different word from "voided-*". If the publish lane matched only the
        "voided" prefix, three refusals would quietly re-admit a film he pulled
        or the door rejected -- the exact opposite of "never void quietly".
        """
        out = pathlib.Path(self.tmp.name) / "aband"
        out.mkdir(parents=True, exist_ok=True)
        (out / ".ship_queue.jsonl").write_text(json.dumps({
            "file": "C:\\x\\gone_final.mp4", "title": "Abandoned at the door",
            "status": "abandoned", "void_tries": 3,
            "hold_reason": "abandoned after 3 re-reads: no search vocabulary"}),
            encoding="utf-8")
        with patch.object(C, "OUTPUT_DIR", out):
            marks = C._void_marks()
            self.assertIn("gone_final.mp4", marks)
            self.assertIn("no search vocabulary", marks["gone_final.mp4"])
            self.assertEqual([p["status"] for p in C.void_pile()],
                             ["abandoned"])
            self.assertFalse(C.void_pile()[0]["re_earnable"])
            self.assertIn("need a re-cut", C.void_pile_line())
            self.assertNotIn("the machine re-earns", C.void_pile_line())
        with patch.object(C, "OUTPUT_DIR", pathlib.Path(self.tmp.name) / "none"):
            self.assertEqual({}, C._void_marks())


    def test_a_finished_run_paints_the_ship_it_earned(self):
        """The end-of-run signal carries a path; the truth lives in the ledger.

        Measured 2026-12-16: the card a run leaves behind said "Upload" over a
        video that had gone public minutes earlier in the same shift, because
        the paint used the path and nothing else. And a file that was rendered
        but never published showed no sign of being unpublished.
        """
        out = pathlib.Path(self.tmp.name) / "output"
        out.mkdir(parents=True, exist_ok=True)
        clip = out / "atlantis_final.mp4"
        clip.write_bytes(b"0" * (4 * 1024 * 1024))
        (out / ".uploads.json").write_text(
            json.dumps([{"id": "ATL123", "title": "Atlantis sunk for a reason",
                         "time": "2026-12-16T23:40", "privacy": "public",
                         "file": clip.name}]), encoding="utf-8")
        (out / (clip.name + ".meta.json")).write_text(json.dumps(
            {"instagram": {"permalink": "https://www.instagram.com/reel/ATL/"}}),
            encoding="utf-8")
        page = self._page(0)
        try:
            page._on_done(str(clip))
            self.settle()
            self.assertIn("public as ATL123", page.last_meta.text())
            self.assertNotIn("not published", page.last_meta.text())
            self.assertEqual("YouTube", page.btn_upload.text())
            self.assertTrue(page.btn_ig.isEnabled())
            self.assertEqual("https://www.instagram.com/reel/ATL/",
                             page._last_ig)
            # A rendered file the ledger has never heard of is not a ship.
            loose = out / "unshipped_cut.mp4"
            loose.write_bytes(b"0" * (2 * 1024 * 1024))
            page._on_done(str(loose))
            self.settle()
            self.assertIn("saved here, not published", page.last_meta.text())
            self.assertEqual("Upload", page.btn_upload.text())
            self.assertFalse(page.btn_ig.isEnabled())
            # And a path to nothing cannot enable the buttons that need a file.
            page._on_done(str(out / "gone_final.mp4"))
            self.settle()
            self.assertIn("file missing", page.last_meta.text())
            self.assertFalse(page.btn_play.isEnabled())
            self.assertFalse(page.btn_upload.isEnabled())
        finally:
            for p in (clip, loose, out / ".uploads.json",
                      out / (clip.name + ".meta.json")):
                if p.exists():
                    p.unlink()
            page.refresh()
            self.settle()


    def test_the_screen_names_where_the_sign_in_actually_lives(self):
        # Measured 2026-12-17: the Accounts and Privacy pages still told the owner
        # his YouTube grant was "<app folder>/token.json", a file that had not
        # existed there since the grant moved to one shared per-machine folder. An
        # empty path on screen is how a working login gets read as a broken one.
        for name in ("app_qt.py", "app.py"):
            src = (ROOT / name).read_text(encoding="utf-8")
            self.assertNotIn('str(C.BASE_DIR / "token.json")', src,
                             f"{name} still advertises the retired per-copy grant")
            self.assertNotIn("this folder: .env and token.json", src,
                             f"{name} still claims the sign-in sits in the app folder")
        import app_qt
        rows = dict(app_qt._state_files())
        where = [v for k, v in rows.items() if "Channel sign-in" in k]
        self.assertTrue(where, "the state list lost the sign-in row")
        import upload_engine
        self.assertEqual(where[0], str(upload_engine.TOKEN_FILE))
        self.assertNotIn(str(ROOT), where[0],
                         "the sign-in row points back inside the install")

    def test_a_state_row_that_cannot_find_a_grant_says_so(self):
        # Planted: an absent credential must read as "nothing linked", never as a
        # path the owner is invited to open.
        import app_qt
        import upload_engine
        original = upload_engine.TOKEN_FILE
        try:
            upload_engine.TOKEN_FILE = ""
            rows = dict(app_qt._state_files())
            where = [v for k, v in rows.items() if "Channel sign-in" in k][0]
            self.assertTrue(where, "the row went blank instead of explaining")
            self.assertNotIn(str(ROOT / "token.json"), where)
        finally:
            upload_engine.TOKEN_FILE = original

    def test_crew_page_fault_card_names_faults_and_keeps_notes_out(self):
        # The card answers one question -- disease or cold? -- so it is tested
        # with both planted: two real faults and three handled notes filed
        # through the ledger's own writers. A card that printed the notes would
        # hand the owner the same 1,262-row wall the file already is, and a card
        # that reads "all clear" on an empty window is the old liar in a coat.
        import failreceipt as FR
        page = None
        for index, entry in enumerate(A.NAV):
            if isinstance(self._page(index), A.CrewPage):
                self.studio._go(index, entry[1])
                self.settle()
                page = self._page(index)
                break
        self.assertIsNotNone(page, "the crew page is not in the shell")
        shelf = pathlib.Path(self.tmp.name) / "ledger"
        shelf.mkdir(parents=True, exist_ok=True)
        rows = shelf / ".fail_receipts.jsonl"
        try:
            with patch.object(FR, "BASE", str(shelf)), \
                    patch.object(FR, "RECEIPTS", str(rows)):
                FR.emit("gate", "EVIDENCE REQUIRED: voice differs from the "
                                "reviewed edition",
                        fallback="re-record that line, then press review it")
                FR.emit("gemini", "HTTP 503 upstream busy",
                        fallback="this lane fell back to groq")
                FR.emit_note("captions", "insert x3 (3 units)",
                             handled="written into the file")
                FR.emit_note("ship-queue", "quiet hours: held until morning",
                             handled="queued, not lost")
                FR.emit_note("table", "plan vote: no draft in front of the "
                                      "table", handled="planning, not a ship")
                self.assertEqual(2, len(FR.faults()),
                                 "the planted faults did not file as faults")
                page._fill_faults()
                self.settle()

                def ink():
                    out = [page.fault_badge.text(), page.fault_note.text()]
                    for i in range(page.fault_lay.count()):
                        it = page.fault_lay.itemAt(i)
                        w = it.widget() if it is not None else None
                        if w is not None:
                            out += [c.text()
                                    for c in w.findChildren(QtWidgets.QLabel)]
                    return "\n".join(str(t) for t in out)

                painted = ink()
                self.assertIn("voice differs", painted)
                self.assertIn("HTTP 503", painted)
                self.assertIn("do this: re-record", painted,
                              "a fault was shown without its fix")
                self.assertEqual([], [s for s in ("insert x3", "quiet hours",
                                                  "plan vote") if s in painted],
                                 "a handled note was painted as a failure")
                self.assertIn("3 notes filed apart", painted)
                self.assertEqual("2 in 24h", page.fault_badge.text())
                rows.write_text("", encoding="utf-8")
                page._fill_faults()
                self.settle()
                empty = ink()
                self.assertIn("No fault in the last 24 hours", empty)
                self.assertIn("no ship", empty,
                              "an empty window was sold as a healthy machine")
                self.assertEqual("0 in 24h", page.fault_badge.text())
        finally:
            page._fill_faults()
            self.settle()


if __name__ == "__main__":
    unittest.main(verbosity=2)
