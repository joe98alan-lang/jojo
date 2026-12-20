"""A file that plays nothing is never allowed to be called a video.

Measured 2026-12-16 on the live shelf: the byte count of an mp4 was never asked
anywhere between ffmpeg and the screen. `os.path.exists` decided that a run was
finished, `glob("*_final.mp4")` decided what the scoreboard showed, and the
upload muzzle only ever asked whether the file was there. So a mux that dies
mid-write -- disk full, process killed, a moov atom never written -- produces a
file that exists, and every layer of this machine then agrees that the owner
has a new video. One of those layers can publish it to the channel.

Four doors had to change, and this file pins all four with plants:

  * main.py `_stub_bytes` / `_unwatchable`: the merge stage's own verdict on the
    file it just wrote, before any ledger is touched;
  * upload_engine.MIN_UPLOAD_BYTES at `upload_video`: the last door with no undo;
  * controller_qt.watchable: the shelf count, the "finished videos" list, and
    the "last video" card;
  * app_qt storage rows: the GB line.

The ffprobe door is driven with a fake probe, because a test that needs ffmpeg
silently becomes a test that skips on the machine that needs it most. The byte
door is proven to need no tool at all.

Offline: no network, no render, temp directories only.
"""
import os
import pathlib
import shutil
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["JOJO_TEST"] = "1"

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import controller_qt as C  # noqa: E402
import main as M  # noqa: E402
import upload_engine as U  # noqa: E402

MB = 1024 * 1024


def _ok_probe(duration="41.2"):
    """A stand-in proc.run that says the container is fine."""
    def _inner(cmd, *a, **kw):
        return types.SimpleNamespace(returncode=0, stdout=duration + "\n",
                                     stderr="")
    return _inner


def _refusing_probe():
    """A stand-in proc.run that says what ffmpeg says about a torn mux."""
    def _inner(cmd, *a, **kw):
        return types.SimpleNamespace(
            returncode=1, stdout="",
            stderr="[mov,mp4,m4a,3gp,3g2,mj2 @ 0x1] moov atom not found\n")
    return _inner


class StubDoorTests(unittest.TestCase):
    """The spine's own door on the file it just merged."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="jojo-stub-")
        self.d = pathlib.Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, name, size, fill=b"x"):
        p = self.d / name
        p.write_bytes(fill * size)
        return p

    def test_floor_is_the_measured_number(self):
        """The constant is a measurement of this shelf, not a round guess."""
        self.assertEqual(1024 * 1024, M.MIN_SHIP_BYTES)
        self.assertEqual(M.MIN_SHIP_BYTES, U.MIN_UPLOAD_BYTES)
        self.assertEqual(M.MIN_SHIP_BYTES, C.MIN_VIDEO_BYTES)
        # Every real finished file on the desk clears it by a wide margin, so
        # no legitimate video is ever refused by this door.
        _smallest = min([p.stat().st_size for p in
                         (ROOT / "output").glob("*_final.mp4")
                         if p.stat().st_size] or [4 * MB])
        self.assertGreater(_smallest, 2 * M.MIN_SHIP_BYTES,
                           "the shelf now holds a file smaller than 2x the "
                           "floor: re-measure before trusting this door")

    def test_planted_stubs_are_named_as_stubs(self):
        self.assertIn("not on disk", M._unwatchable(self.d / "gone.mp4"))
        self.assertIn("holds 0 bytes",
                      M._unwatchable(self._write("stub.mp4", 0)))
        self.assertIn("bytes", M._unwatchable(self._write("part.mp4", 700 * 1024)))
        with patch.object(M, "_run", _refusing_probe()):
            self.assertIn("moov atom not found",
                          M._unwatchable(self._write("torn.mp4", 3 * MB)))

    def test_byte_door_needs_no_helper_binary(self):
        """A machine without ffmpeg must still refuse a 0-byte mux."""
        def _boom(*a, **kw):
            raise AssertionError("the byte door must not shell out")
        with patch.object(M, "_run", _boom):
            self.assertIn("0 bytes", M._unwatchable(self._write("s.mp4", 0)))
            self.assertTrue(M._stub_bytes(self._write("t.mp4", 0)))
            self.assertTrue(M._stub_bytes(self.d / "nowhere.mp4"))

    def test_a_healthy_file_passes(self):
        _p = self._write("good.mp4", 3 * MB)
        with patch.object(M, "_run", _ok_probe("41.2")):
            self.assertEqual("", M._unwatchable(_p))
        self.assertFalse(M._stub_bytes(_p))

    def test_a_silent_container_is_a_blind_spot_not_a_pass(self):
        """No ffprobe is not the same as a clean ffprobe: the file may still
        ship, but the machine files that it never looked."""
        _p = self._write("big.mp4", 3 * MB)
        filed = []
        with patch.object(M, "_run", _ok_probe()), \
                patch.object(M, "_note_dark",
                             lambda n, w: filed.append((n, w))):
            self.assertEqual("", M._unwatchable(_p))
        with patch.object(M, "_run", side_effect=FileNotFoundError("ffprobe")), \
                patch.object(M, "_note_dark",
                             lambda n, w: filed.append((n, w))):
            self.assertEqual("", M._unwatchable(_p))
        self.assertTrue([f for f in filed if "not installed" in f[1]],
                        "a missing probe passed in silence")

    def test_zero_second_container_is_refused(self):
        _p = self._write("hollow.mp4", 3 * MB)
        with patch.object(M, "_run", _ok_probe("0.00")):
            self.assertIn("0.00s", M._unwatchable(_p))


class MuzzleDoorTests(unittest.TestCase):
    """The upload call itself, which is the one door with no undo."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="jojo-muzzle-")
        self.d = pathlib.Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_stub_never_reaches_the_api(self):
        _stub = self.d / "stub_final.mp4"
        _stub.write_bytes(b"")
        _service = object()  # any call into it would raise, not upload
        with self.assertRaises(U.UploadRefused) as got:
            U.upload_video(_service, str(_stub), "A real title here",
                           "A real description.")
        self.assertIn("Stub refusal", str(got.exception))

    def test_missing_file_is_still_a_named_failure(self):
        with self.assertRaises(FileNotFoundError):
            U.upload_video(object(), str(self.d / "nope.mp4"),
                           "A real title here", "desc")


class ShelfTruthTests(unittest.TestCase):
    """What the owner is shown about his own folder."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="jojo-shelf-")
        self.d = pathlib.Path(self.tmp.name)
        (self.d / "real_final.mp4").write_bytes(b"x" * (3 * MB))
        (self.d / "stub_final.mp4").write_bytes(b"")
        (self.d / "torn_final.mp4").write_bytes(b"x" * (600 * 1024))
        self.patches = [patch.object(C, "OUTPUT_DIR", self.d),
                        patch.object(C, "_shipped_stems", return_value=set()),
                        patch.object(C, "_uploads_ledger", return_value=[]),
                        patch.object(C, "_jsonl_count", return_value=0)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def test_planted_files_split_the_way_the_door_says(self):
        self.assertTrue(C.watchable(self.d / "real_final.mp4"))
        self.assertFalse(C.watchable(self.d / "stub_final.mp4"))
        self.assertFalse(C.watchable(self.d / "torn_final.mp4"))
        self.assertFalse(C.watchable(self.d / "nothing.mp4"))
        self.assertFalse(C.watchable(""))

    def test_scoreboard_counts_only_watchable_files(self):
        _ready, _up, _q, _disk = C.machine_counts()
        self.assertEqual(1, _ready, "a stub was counted as rendered")
        self.assertEqual(1, _disk, "a stub was counted on disk")

    def test_finished_videos_and_last_ship_hide_the_stub(self):
        _ctl = C.Controller.__new__(C.Controller)
        _names = [p.name for p in _ctl.finished_videos()]
        self.assertEqual(["real_final.mp4"], _names)
        (self.d / "stub_final.mp4").touch()  # newest by mtime on purpose
        _path, _title, _vid = C.last_ship()
        self.assertNotIn("stub", os.path.basename(_path),
                         "the Make page offered an unwatchable file to play")
        self.assertEqual("real_final.mp4", os.path.basename(_path))

    def test_ledger_row_with_stub_bytes_is_not_named_as_the_last_video(self):
        """The upload really happened once; the file on disk is now a husk.
        Naming it as "your last video" sells the owner a play button."""
        (self.d / ".uploads.json").write_text(
            '[{"file": "stub_final.mp4", "title": "Shipped Once", '
            '"id": "abc123"}]', encoding="utf-8")
        with patch.object(C, "_uploads_ledger",
                          return_value=[{"file": "stub_final.mp4",
                                         "title": "Shipped Once",
                                         "id": "abc123"}]):
            _path, _title, _vid = C.last_ship()
        self.assertNotEqual("stub_final.mp4", os.path.basename(_path))


class StorageRowTests(unittest.TestCase):
    def test_storage_row_does_not_call_a_stub_a_finished_video(self):
        import app_qt as A
        tmp = tempfile.TemporaryDirectory(prefix="jojo-store-")
        d = pathlib.Path(tmp.name)
        (d / "real_final.mp4").write_bytes(b"x" * (3 * MB))
        (d / "stub_final.mp4").write_bytes(b"")
        try:
            with patch.object(C, "OUTPUT_DIR", d):
                rows = dict(A._storage_rows())
            self.assertIn("Finished videos", rows)
            self.assertTrue(rows["Finished videos"].startswith("1 files"),
                            f"storage row counted a stub: {rows['Finished videos']}")
        finally:
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main(verbosity=2)
