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

    def test_review_search_and_reset(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest

        win = self.win
        win.resize(920, 590)
        win.demo.click()
        self.wait()
        self.assertTrue(win.left.compact)
        self.assertTrue(win.filters["review"].isVisible())
        win.filters["review"].click()
        self.assertEqual(win.model.rowCount(), 5)
        self.assertTrue(all(row.status != "same" for row in win.model.rows))
        win.search.setText("no-such-file")
        win.apply_filter()
        self.assertTrue(win.no_results.isVisible())
        win.reset.click()
        self.assertEqual(win.model.rowCount(), 8)
        self.assertEqual(win.search.text(), "")
        self.assertFalse(win.no_results.isVisible())

        win.activateWindow()
        win.table.setFocus()
        self.app.processEvents()
        win.table.selectRow(1)
        with patch("copycheck.gui.inspector") as inspect:
            QTest.keyClick(win.table, Qt.Key_Return)
            inspect.assert_called_once_with(win, win.model.rows[1], win.result)
        win.search.setFocus()
        win.search.setText("notes")
        win.apply_filter()
        QTest.keyClick(win.search, Qt.Key_Escape)
        self.assertEqual(win.model.rowCount(), 8)

    def test_remove_one_folder_and_replace_example(self):
        win = self.win
        with tempfile.TemporaryDirectory() as tmp:
            source, backup = Path(tmp) / "Original", Path(tmp) / "Backup"
            source.mkdir()
            backup.mkdir()
            win.left.set_path(source)
            win.right.set_path(backup)
            self.assertTrue(win.start.isEnabled())
            self.assertTrue(win.left.remove.isVisible())
            win.right.remove.click()
            self.assertEqual(win.left.path, source)
            self.assertIsNone(win.right.path)
            self.assertFalse(win.start.isEnabled())
            win.clear.click()
            win.demo.click()
            self.wait()
            example = win.example.root
            win.left.set_path(source)
            self.assertFalse(example.exists())
            self.assertFalse(win.left.compact)
            self.assertEqual(win.left.path, source)
            self.assertIsNone(win.right.path)
            self.assertFalse(win.start.isEnabled())

    def test_modes_and_language_fit_compact_window(self):
        from copycheck import i18n

        win = self.win
        win.resize(920, 590)
        for language in (False, True):
            if language != i18n.chinese:
                win.language.click()
            for mode in ("snapshot", "verify", "compare"):
                win.tabs[mode].click()
                self.app.processEvents()
                self.assertTrue(win.start.isVisible())
                self.assertEqual(win.left.isVisible(), mode != "verify")
                self.assertEqual(win.reference.isVisible(), mode == "verify")
                self.assertEqual(win.right.isVisible(), mode != "snapshot")
                self.assertEqual(win.ignore.isVisible(), mode != "verify")
                self.assertEqual(win.demo.isVisible(), mode == "compare")
                self.assertTrue(
                    win.rect().contains(win.start.mapTo(win, win.start.rect().center()))
                )
                for picker in win.pickers:
                    if picker.isVisible():
                        self.assertGreaterEqual(picker.height(), 220)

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
                self.wait()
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

    def test_demo_preserves_added_and_modified_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            demo = Path(tmp) / "demo"
            demo.mkdir()
            with patch("copycheck.example.tempfile.mkdtemp", return_value=str(demo)):
                self.win.demo.click()
                self.wait()
            user_file = self.win.left.path / "added.txt"
            changed = self.win.right.path / "Documents" / "Notes.txt"
            generated = self.win.left.path / "Documents" / "Notes.txt"
            user_file.write_text("private")
            changed.write_text("edited by user")
            self.win.clear.click()
            self.assertEqual(user_file.read_text(), "private")
            self.assertEqual(changed.read_text(), "edited by user")
            self.assertFalse(generated.exists())

    def test_export_cancel_keeps_selection_and_previous_report(self):
        self.win.demo.click()
        self.wait()
        self.win.filters["missing"].click()
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "previous.csv"
            report.write_bytes(b"old")
            from copycheck.engine import Cancelled

            def slow_save(*args, cancel, **kwargs):
                if cancel.wait(2):
                    raise Cancelled()

            with (
                patch.object(QFileDialog, "getSaveFileName", return_value=(str(report), "")),
                patch("copycheck.gui.save_csv", side_effect=slow_save),
            ):
                self.win.csv.click()
                self.assertFalse(self.win.left.isEnabled())
                self.win.start.click()
                self.wait()
            self.assertEqual(report.read_bytes(), b"old")
            self.assertTrue(self.win.csv.isVisible())
            self.assertEqual(self.win.model.rowCount(), 2)

    def test_select_any_candidate_in_inspector(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QComboBox, QPushButton

        from copycheck.i18n import t

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, backup = root / "a", root / "b"
            source.mkdir()
            backup.mkdir()
            (source / "old").write_bytes(b"data")
            for name in ("first", "second"):
                (backup / name).write_bytes(b"data")
            self.win.left.set_path(source)
            self.win.right.set_path(backup)
            self.win.start.click()
            self.wait()
            self.win.filters["missing"].click()

            def choose():
                dialog = self.app.activeModalWidget()
                try:
                    choices = dialog.findChild(QComboBox)
                    choices.setCurrentIndex(1)
                    buttons = [
                        item
                        for item in dialog.findChildren(QPushButton)
                        if item.text() == t("locate")
                    ]
                    buttons[-1].click()
                finally:
                    dialog.accept()

            with patch("copycheck.widgets.locate") as locate:
                QTimer.singleShot(0, choose)
                self.win.open_row(0)
            locate.assert_called_once_with(backup.resolve() / "second")

    def test_cancel_releases_controls(self):
        self.win.demo.click()
        self.win.stop()
        self.wait()
        self.assertIsNone(self.win.result)
        self.assertTrue(self.win.start.isEnabled())
        self.assertTrue(self.win.left.isEnabled())
