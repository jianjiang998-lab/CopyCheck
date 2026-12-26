"""Exercise the same signals, worker thread and dialogs used by the desktop."""

import importlib.util
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

if importlib.util.find_spec("PySide6"):
    from PySide6.QtWidgets import QApplication, QFileDialog

    from copycheck.gui import Window, configure


@unittest.skipUnless(importlib.util.find_spec("PySide6"), "install the desktop extra")
class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication(["CopyCheck", "-platform", "offscreen"])
        configure(cls.app)

    def setUp(self):
        self.win = Window()
        self.addCleanup(self.win.close)
        self.win.show()
        self.app.processEvents()

    def wait(self):
        deadline = time.monotonic() + 10
        while self.win.worker and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.01)
        self.assertIsNone(self.win.worker)
        self.app.processEvents()

    def test_demo_filter_swap_export(self):
        self.assertFalse(self.win.start.isEnabled())
        self.win.demo.click()
        self.wait()
        self.assertEqual(self.win.result.counts["changed"], 1)
        self.win.filters["missing"].click()
        self.assertEqual(self.win.model.rowCount(), 2)
        self.win.search.setText("itinerary")
        self.win.apply_filter()
        self.assertEqual(self.win.model.rowCount(), 1)
        self.win.language.click()
        self.assertEqual(self.win.model.rowCount(), 1)
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "review.csv"
            with patch.object(QFileDialog, "getSaveFileName", return_value=(str(report), "")):
                self.win.csv.click()
            self.assertEqual(len(report.read_text(encoding="utf-8-sig").splitlines()), 9)
        first = self.win.left.path
        self.win.swap.click()
        self.assertEqual(self.win.right.path, first)
        self.assertIsNone(self.win.result)
        self.win.clear.click()
        self.assertFalse(self.win.start.isEnabled())
        self.assertFalse(first.exists())

    def test_create_and_recheck_with_original_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "photos"
            folder.mkdir()
            (folder / "photo.jpg").write_bytes(b"data")
            manifest = root / "snapshot.json"
            self.win.tabs["snapshot"].click()
            self.win.left.set_path(folder)
            with patch.object(QFileDialog, "getSaveFileName", return_value=(str(manifest), "")):
                self.win.start.click()
                self.wait()
            self.assertTrue(manifest.is_file())
            copy = root / "backup"
            folder.rename(copy)
            self.win.tabs["verify"].click()
            self.win.reference.set_path(manifest)
            self.win.right.set_path(copy)
            self.win.start.click()
            self.wait()
            self.assertEqual(self.win.result.counts, {"same": 1})
            self.assertFalse(self.win.save.isVisible())
            (copy / "photo.jpg").write_bytes(b"DATA")
            self.win.start.click()
            self.wait()
            self.assertEqual(self.win.result.counts, {"changed": 1})

    def test_cancel_releases_controls(self):
        self.win.demo.click()
        self.win.stop()
        self.wait()
        self.assertIsNone(self.win.result)
        self.assertTrue(self.win.start.isEnabled())
        self.assertTrue(self.win.left.isEnabled())
