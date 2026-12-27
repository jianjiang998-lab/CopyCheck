import csv
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import patch

from copycheck.engine import CHUNK, Cancelled, CheckError, read_file, run
from copycheck.html_report import save_html
from copycheck.reports import checksum, save_csv, save_manifest


class VerificationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.left = self.base / "original"
        self.right = self.base / "copy"
        self.left.mkdir()
        self.right.mkdir()
        self.manifest = self.base / "reference.json"

    def populate(self, left, right):
        for folder, files in ((self.left, left), (self.right, right)):
            for path, data in files.items():
                item = folder / path
                item.parent.mkdir(exist_ok=True, parents=True)
                item.write_bytes(data)

    def compare(self, **kwargs):
        return run("compare", self.left, self.right, **kwargs)

    def test_all_differences_and_multiple_rename_candidates(self):
        self.populate(
            {"a": b"abc", "b": b"old", "z": b"b", "gone": b""},
            {"a": b"abc", "b": b"new", "c": b"b", "sub/d": b"b"},
        )
        result = self.compare()
        self.assertEqual(result.exit_code, 1)
        self.assertEqual(result.counts, {"missing": 2, "extra": 2, "changed": 1, "same": 1})
        row = next(r for r in result.rows if r.path == "z")
        self.assertEqual((row.candidate, row.candidate_count), ("c", 2))
        self.assertEqual(row.candidates, ("c", "sub/d"))
        self.assertEqual(
            result.rows[0].left.digest,
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        )

    def test_manifest_without_original(self):
        data = {"照片/一 张.jpg": b"abc", ".hidden": b"", "zero": b"\0" * (CHUNK + 1)}
        self.populate(data, data)
        result = self.compare()
        self.assertEqual(result.exit_code, 0)
        save_manifest(self.manifest, result)
        self.assertNotIn(str(self.base), self.manifest.read_text())
        self.left.rename(self.base / "offline")
        self.assertEqual(run("verify", self.manifest, self.right).exit_code, 0)
        (self.right / "zero").write_bytes(b"x")
        self.assertEqual(run("verify", self.manifest, self.right).counts["changed"], 1)

    def test_metadata_filter_is_preserved(self):
        self.populate({"keep": b"abc", ".DS_Store": b"1"}, {"keep": b"abc", "x/thumbs.DB": b"2"})
        self.assertEqual(self.compare().exit_code, 1)
        result = run("snapshot", self.left, ignore_system=True)
        self.assertEqual(result.counts, {"recorded": 1})
        save_manifest(self.manifest, result)
        checked = run("verify", self.manifest, self.right)
        self.assertEqual(checked.exit_code, 0)
        self.assertEqual(checked.backup.skipped, 1)

    def test_invalid_manifest(self):
        self.populate({"a": b"1"}, {})
        save_manifest(self.manifest, self.compare())
        data = json.loads(self.manifest.read_bytes())
        data["files"][0]["bytes"] = 2
        self.manifest.write_text(json.dumps(data))
        with self.assertRaisesRegex(CheckError, "corrupt"):
            run("verify", self.manifest, self.right)
        del data["checksum"]
        for name in ("../escape", "/etc/file", "C:\\temp", "folder/../name", "."):
            data["files"][0]["path"] = name
            self.manifest.write_text(json.dumps(dict(data, checksum=checksum(data))))
            with self.assertRaisesRegex(CheckError, "invalid"):
                run("verify", self.manifest, self.right)
        self.manifest.write_text("not json")
        with self.assertRaises(CheckError):
            run("verify", self.manifest, self.right)

    def test_no_green_for_empty_reference(self):
        result = self.compare()
        self.assertEqual(result.exit_code, 2)
        self.assertFalse(result.can_save)
        with self.assertRaises(CheckError):
            save_manifest(self.manifest, result)

    def test_overlap_in_both_directions(self):
        for a, b in ((self.left, self.left), (self.left, self.base), (self.base, self.left)):
            with self.assertRaisesRegex(CheckError, "overlap"):
                run("compare", a, b)

    def test_cancel(self):
        self.populate({"large": b"0" * (CHUNK * 3)}, {})
        cancel = Event()

        def stop(progress):
            if progress.phase == "hash":
                cancel.set()

        with self.assertRaises(Cancelled):
            self.compare(cancel=cancel, notify=stop)

    def test_update_and_insertion_after_first_hash(self):
        self.populate({"f": b"abc"}, {"f": b"abc"})

        def mutate(progress):
            if progress.phase == "hash" and progress.side == 1 and not progress.path:
                (self.left / "f").write_bytes(b"changed")
                (self.left / "late").touch()

        result = self.compare(notify=mutate)
        self.assertEqual(result.counts, {"unverified": 2})
        self.assertFalse(result.can_save)

    def test_read_denied_does_not_become_difference(self):
        self.populate({"f": b"x"}, {"f": b"x"})
        original = os.open

        def deny(path, flags):
            if path == self.left / "f":
                raise PermissionError(13, "denied")
            return original(path, flags)

        with patch("copycheck.engine.os.open", side_effect=deny):
            result = self.compare()
        self.assertEqual(result.rows[0].status, "unverified")
        self.assertFalse(result.can_save)

    def test_unreadable_subtree(self):
        self.populate({"dir/a": b"a"}, {"dir/a": b"a"})
        original = os.scandir

        def blocked(path):
            if path == self.right / "dir":
                raise PermissionError(13, "denied")
            return original(path)

        with patch("copycheck.engine.os.scandir", side_effect=blocked):
            result = self.compare()
        self.assertEqual(result.counts, {"unverified": 2})
        self.assertEqual(result.exit_code, 2)

    @unittest.skipIf(os.name == "nt", "symlink privileges depend on Windows developer mode")
    def test_links_and_fifo_are_never_followed(self):
        (self.left / "loop").symlink_to(self.left)
        os.mkfifo(self.left / "pipe")
        self.assertEqual(self.compare().counts, {"unverified": 2})

    def test_csv_protects_formulas_and_export_location(self):
        self.populate({"=2+2": b"", "comma,here": b"a"}, {})
        result = self.compare()
        report = self.base / "results.csv"
        save_csv(report, result)
        with report.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual([r["relative_path"] for r in rows], ["'=2+2", "comma,here"])
        with self.assertRaises(FileExistsError):
            save_csv(report, result)
        with self.assertRaises(CheckError):
            save_csv(self.left / "do-not-write.csv", result, replace=True)
        self.assertFalse((self.left / "do-not-write.csv").exists())

    def test_export_on_filesystem_without_hard_links(self):
        self.populate({"small": b"abc"}, {"small": b"abc"})
        result = self.compare()
        with patch("copycheck.reports.os.link", side_effect=OSError("unsupported")):
            save_manifest(self.manifest, result)
        self.assertEqual(run("verify", self.manifest, self.right).exit_code, 0)

    def test_stop_during_fallback_copy_discards_partial_report(self):
        self.populate({"a": b"x"}, {})
        report = self.base / "report.csv"
        stop = Event()
        flushes = []

        def stop_during_copy(fd):
            flushes.append(fd)
            if len(flushes) == 2:
                stop.set()

        with (
            patch("copycheck.reports.os.link", side_effect=OSError("unsupported")),
            patch("copycheck.reports.os.fsync", side_effect=stop_during_copy),
            self.assertRaises(Cancelled),
        ):
            save_csv(report, self.compare(), cancel=stop)
        self.assertFalse(report.exists())
        self.assertFalse(list(self.base.glob(".copycheck-*")))

    @unittest.skipIf(os.name == "nt", "Windows locks the open destination")
    def test_failed_fallback_copy_preserves_replacement(self):
        self.populate({"a": b"x"}, {})
        report = self.base / "report.csv"

        def replace_during_copy(fd):
            if report.exists():
                report.rename(self.base / "moved")
                report.write_bytes(b"other writer")
                raise OSError("flush failed")

        with (
            patch("copycheck.reports.os.link", side_effect=OSError("unsupported")),
            patch("copycheck.reports.os.fsync", side_effect=replace_during_copy),
            self.assertRaisesRegex(OSError, "flush failed"),
        ):
            save_csv(report, self.compare())
        self.assertEqual(report.read_bytes(), b"other writer")

    def test_partial_export_keeps_existing_report(self):
        report = self.base / "baseline.csv"
        report.write_bytes(b"original")
        self.populate({"small": b"abc"}, {})
        with (
            patch("copycheck.reports.safe_cell", side_effect=OSError("disk full")),
            self.assertRaises(OSError),
        ):
            save_csv(report, self.compare(), replace=True)
        self.assertEqual(report.read_bytes(), b"original")
        self.assertFalse(list(self.base.glob(".copycheck-*")))

    def test_interrupted_read_leaves_no_manifest(self):
        self.populate({"interrupted": b"a"}, {})
        with patch("copycheck.engine.os.open", side_effect=PermissionError("denied")):
            result = run("snapshot", self.left)
        with self.assertRaisesRegex(CheckError, "incomplete"):
            save_manifest(self.manifest, result)
        self.assertFalse(self.manifest.exists())

    def test_shared_hard_link_is_not_an_independent_backup(self):
        self.populate({"original": b"data"}, {})
        os.link(self.left / "original", self.right / "original")
        result = self.compare()
        self.assertEqual(result.exit_code, 2)
        self.assertEqual(result.counts, {"unverified": 1})
        self.assertEqual(result.rows[0].right.error, "shared")
        self.assertTrue(result.can_save)
        self.assertTrue(result.rows[0].left.digest)

    def test_hard_links_within_each_tree_are_fine(self):
        files = {"a": b"data"}
        self.populate(files, files)
        for root in (self.left, self.right):
            os.link(root / "a", root / "b")
        self.assertEqual(self.compare().counts, {"same": 2})

    def test_late_addition_during_second_recheck(self):
        self.populate({"d/a": b"ok"}, {"d/a": b"ok"})
        new_file = self.left / "d" / "late"

        def add_file(progress):
            if progress.phase == "recheck" and progress.side == 1 and not new_file.exists():
                new_file.write_bytes(b"late")
                os.utime(new_file.parent, (1700000000, 1700000000))

        result = self.compare(notify=add_file)
        self.assertEqual(result.counts, {"unverified": 1, "same": 1})
        self.assertEqual(result.rows[1].path, "d/late")
        self.assertFalse(result.can_save)

    def test_in_place_edit_during_backup_recheck_is_not_a_match(self):
        files = {"photo.jpg": b"old"}
        self.populate(files, files)
        photo = self.left / "photo.jpg"

        def edit(progress):
            if progress.phase == "recheck" and progress.side == 1 and not progress.path:
                photo.write_bytes(b"new")
                os.utime(photo, (1700000000, 1700000000))

        with patch("copycheck.engine.read_file", wraps=read_file) as read:
            result = self.compare(notify=edit)
        self.assertEqual(read.call_count, 2)
        self.assertEqual(result.counts, {"unverified": 1})
        self.assertEqual(result.exit_code, 2)
        self.assertEqual(result.rows[0].left.error, "unstable")
        self.assertFalse(result.can_save)

    def test_late_edit_invalidates_duplicate_group_and_move(self):
        self.populate({"one": b"abc", "two": b"abc", "three": b"abc"}, {"moved": b"abc"})
        changed = self.left / "two"

        def edit(progress):
            if progress.phase == "finish" and not progress.path:
                changed.write_bytes(b"longer")

        result = run("duplicates", self.left, notify=edit)
        self.assertEqual(result.counts, {"duplicate": 2, "unverified": 1})
        self.assertEqual(result.groups[0].paths, ("one", "three"))
        self.assertEqual(result.repeated_bytes, 3)
        changed.write_bytes(b"abc")
        result = self.compare(notify=edit)
        moved = next(row for row in result.rows if row.path == "moved")
        self.assertEqual(moved.candidates, ("one", "three"))
        self.assertEqual(result.exit_code, 2)

    def test_late_change_to_manifest_backup_is_unverified(self):
        files = {"a": b"old"}
        self.populate(files, files)
        save_manifest(self.manifest, self.compare())

        def edit(progress):
            if progress.phase == "finish" and not progress.path:
                (self.right / "a").write_bytes(b"changed")

        result = run("verify", self.manifest, self.right, notify=edit)
        self.assertEqual(result.counts, {"unverified": 1})
        self.assertEqual(result.rows[0].right.error, "unstable")

    def test_root_swapped_before_initial_walk(self):
        self.populate({"a": b"data"}, {"a": b"data"})

        def replace(progress):
            if progress.phase == "scan" and progress.side == 0 and not progress.path:
                self.left.rename(self.base / "previous")
                self.left.mkdir()
                (self.left / "a").write_bytes(b"data")

        with self.assertRaisesRegex(CheckError, "root_changed"):
            self.compare(notify=replace)

    def test_export_after_rename_protects_new_location(self):
        self.populate({"a": b"abc"}, {})
        result = self.compare()
        moved = self.base / "moved"
        self.left.rename(moved)
        save_csv(self.base / "review.csv", result)
        save_manifest(self.manifest, result)
        with self.assertRaisesRegex(CheckError, "outside"):
            save_csv(moved / "inside.csv", result)
        self.assertEqual(run("verify", self.manifest, moved).exit_code, 0)

    def test_relocated_manifest_cannot_be_overwritten_by_report(self):
        self.populate({"a": b"abc"}, {})
        save_manifest(self.manifest, self.compare())
        result = run("verify", self.manifest, self.right)
        new = self.base / "new.json"
        self.manifest.rename(new)
        with self.assertRaisesRegex(CheckError, "unsafe_output"):
            save_csv(new, result, replace=True)
        self.assertEqual(run("verify", new, self.left).exit_code, 0)

    def test_legacy_json_and_duplicate_keys(self):
        self.populate({"a": b"data"}, {})
        save_manifest(self.manifest, self.compare())
        raw = self.manifest.read_text()
        old = json.loads(raw)
        digest = old.pop("checksum")
        encoded = json.dumps(old, sort_keys=True, separators=(",", ":")).encode("ascii")
        self.assertEqual(hashlib.sha256(encoded).hexdigest(), digest)
        self.manifest.write_text('{"format":"other",' + raw[1:])
        with self.assertRaisesRegex(CheckError, "invalid"):
            run("verify", self.manifest, self.left)
        old["files"].append(dict(old["files"][0], path="a/sub"))
        self.manifest.write_text(json.dumps(dict(old, checksum=checksum(old))))
        with self.assertRaisesRegex(CheckError, "invalid"):
            run("verify", self.manifest, self.left)

    def test_cancelled_export_preserves_previous_files(self):
        self.populate({"a": b"abc"}, {})
        result = self.compare()
        cancel = Event()
        cancel.set()
        for writer in (save_manifest, save_csv):
            self.manifest.write_bytes(b"previous")
            with self.assertRaises(Cancelled):
                writer(self.manifest, result, replace=True, cancel=cancel)
            self.assertEqual(self.manifest.read_bytes(), b"previous")
        self.assertFalse(list(self.base.glob(".copycheck-*")))

    def test_concurrent_update_preserves_other_writer(self):
        from copycheck.reports import output

        self.populate({"a": b"abc"}, {})
        result = self.compare()
        report = self.base / "results.csv"
        for existing in (False, True):
            if existing:
                report.write_bytes(b"old")
            with (
                self.assertRaises((CheckError, FileExistsError)),
                output(report, result, True) as stream,
            ):
                stream.write("ours")
                report.write_bytes(b"another writer")
            self.assertEqual(report.read_bytes(), b"another writer")
        self.assertFalse(list(self.base.glob(".copycheck-*")))

    def test_cli_checks_both_paths_before_export(self):
        self.populate({"a": b"x"}, {})
        self.manifest.write_bytes(b"already exists")
        report = self.base / "review.csv"
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "copycheck",
                "snapshot",
                self.left,
                "--csv",
                report,
                "--manifest",
                self.manifest,
            ],
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertFalse(report.exists())
        self.assertEqual(self.manifest.read_bytes(), b"already exists")

    def test_duplicates_only_read_size_candidates_and_group_by_digest(self):
        self.populate(
            {
                "a": b"abc",
                "sub/b": b"abc",
                "c": b"def",
                "d": b"def",
                "e": b"def",
                "different": b"ghi",
                "alone": b"1234",
                "zero": b"",
                "zero2": b"",
            },
            {},
        )
        with patch("copycheck.engine.read_file", wraps=read_file) as read:
            result = run("duplicates", self.left)
        self.assertEqual(
            {call.args[1] for call in read.call_args_list},
            {"a", "sub/b", "c", "d", "e", "different"},
        )
        self.assertEqual([g.paths for g in result.groups], [("c", "d", "e"), ("a", "sub/b")])
        self.assertEqual([g.number for g in result.groups], [1, 2])
        self.assertEqual(result.repeated_bytes, 9)
        self.assertEqual(result.exit_code, 1)
        self.assertEqual(result.counts, {"duplicate": 5})
        self.assertIs(result.rows[0].group, result.rows[2].group)
        self.assertFalse(result.can_save)
        with self.assertRaises(CheckError):
            save_manifest(self.manifest, result)
        self.assertEqual(run("duplicates", self.left, min_bytes=4).exit_code, 0)
        for value in (0, -1, 1.5, True):
            with self.assertRaises(CheckError):
                run("duplicates", self.left, min_bytes=value)

    def test_duplicate_hard_links_and_system_files(self):
        self.populate({"a": b"abc", ".DS_Store": b"abc"}, {})
        os.link(self.left / "a", self.left / "alias")
        self.assertEqual(run("duplicates", self.left, ignore_system=True).exit_code, 0)
        result = run("duplicates", self.left)
        self.assertEqual(result.repeated_bytes, 3)
        self.assertEqual(result.groups[0].paths, (".DS_Store", "a"))

    def test_duplicate_change_is_unverified(self):
        self.populate({"a": b"abc", "b": b"abc"}, {})

        def change(info):
            if info.phase == "recheck" and not info.path:
                (self.left / "b").write_bytes(b"different")

        result = run("duplicates", self.left, notify=change)
        self.assertEqual(result.exit_code, 2)
        self.assertEqual(result.counts, {"unverified": 1})
        self.assertEqual(result.rows[0].path, "b")
        self.assertFalse(result.groups)

    def test_pause_during_grouping_rechecks_changes_on_resume(self):
        self.populate({"a": b"abc", "b": b"abc"}, {})
        paused, blocked = Event(), Event()

        class PauseSignal:
            def is_set(self):
                if paused.is_set():
                    blocked.set()
                    return True
                return False

        def pause_at_end(info):
            if info.phase == "finish" and not blocked.is_set():
                paused.set()

        with ThreadPoolExecutor(1) as pool:
            job = pool.submit(
                run, "duplicates", self.left, pause=PauseSignal(), notify=pause_at_end
            )
            try:
                self.assertTrue(blocked.wait(3))
                (self.left / "a").write_bytes(b"changed")
                self.assertFalse(job.done())
            finally:
                paused.clear()
            result = job.result(timeout=3)
        self.assertEqual(result.counts, {"unverified": 1})
        self.assertFalse(result.groups)

    def test_cancel_while_paused(self):
        paused, stop = Event(), Event()
        paused.set()
        with ThreadPoolExecutor(1) as pool:
            job = pool.submit(self.compare, pause=paused, cancel=stop)
            try:
                self.assertFalse(job.done())
                stop.set()
                with self.assertRaises(Cancelled):
                    job.result(timeout=3)
            finally:
                paused.clear()

    def test_duplicate_filtered_csv_and_private_html(self):
        self.populate({"=1&x.txt": b"abc", "other.txt": b"abc"}, {})
        result = run("duplicates", self.left, min_bytes=3)
        first = result.rows[:1]
        report = self.base / "view.csv"
        save_csv(report, result, rows=first)
        with report.open(encoding="utf-8-sig", newline="") as f:
            (row,) = csv.DictReader(f)
        self.assertEqual(row["relative_path"], "'=1&x.txt")
        self.assertEqual((row["copies"], row["group"], row["min_bytes"]), ("2", "1", "3"))
        self.assertEqual(row["sha256"], hashlib.sha256(b"abc").hexdigest())
        first[0].path = "<script>test</script> & 'file'"
        html = self.base / "view.html"
        save_html(html, result, chinese=True, rows=first)
        text = html.read_text(encoding="utf-8")
        self.assertIn("筛选结果", text)
        self.assertIn("&lt;script&gt;test&lt;/script&gt; &amp;", text)
        for hidden in (str(self.left), "<script>", "other.txt", "https://"):
            self.assertNotIn(hidden, text)
        with self.assertRaises(CheckError):
            save_html(self.left / "bad.html", result)
        stop = Event()
        stop.set()
        with self.assertRaises(Cancelled):
            save_html(html, result, replace=True, cancel=stop)
        self.assertEqual(html.read_text(encoding="utf-8"), text)

    def test_cli_redirected_output_preserves_unicode_in_reports(self):
        self.populate({"照片.jpg": b"1"}, {})
        report = self.base / "records.csv"
        child = subprocess.run(
            [sys.executable, "-m", "copycheck", "compare", self.left, self.right, "--csv", report],
            env=dict(os.environ, PYTHONIOENCODING="ascii"),
            capture_output=True,
            check=False,
        )
        self.assertEqual(child.returncode, 1, child.stderr)
        self.assertIn("照片.jpg", report.read_text(encoding="utf-8-sig"))

    def test_cli_invalid_snapshot_does_not_leave_reports(self):
        report = self.base / "review.csv"
        html = self.base / "review.html"
        child = subprocess.run(
            [
                sys.executable,
                "-m",
                "copycheck",
                "snapshot",
                self.left,
                "--manifest",
                self.manifest,
                "--csv",
                report,
                "--html",
                html,
            ],
            capture_output=True,
            check=False,
        )
        self.assertEqual(child.returncode, 2)
        self.assertFalse(any(p.exists() for p in (self.manifest, report, html)))

    def test_cli_reports_and_duplicate_status(self):
        self.populate({"same": b"photo", "gone": b"photo"}, {"same": b"photo"})

        def cli(*args):
            return subprocess.run(
                [sys.executable, "-m", "copycheck", *args], check=False, capture_output=True
            )

        report = self.base / "check.html"
        table = self.base / "check.csv"
        status = cli(
            "compare",
            self.left,
            self.right,
            "--review-only",
            "--html",
            report,
            "--csv",
            table,
            "--manifest",
            self.manifest,
        )
        self.assertEqual(status.returncode, 1, status.stderr)
        self.assertIn("gone", report.read_text(encoding="utf-8"))
        self.assertNotIn(">same<", report.read_text(encoding="utf-8"))
        self.assertNotIn("same", table.read_text(encoding="utf-8-sig"))
        self.assertEqual(len(json.loads(self.manifest.read_bytes())["files"]), 2)
        self.assertEqual(cli("duplicates", self.left, "--min-bytes", "6").returncode, 0)
        found = cli("duplicates", self.left, "--min-bytes", "5")
        self.assertEqual(found.returncode, 1)
        self.assertIn(b"repeated_bytes=5", found.stdout)
        self.assertEqual(cli("duplicates", self.left, "--min-bytes", "0").returncode, 2)

    def test_cli(self):
        self.populate({"f": b"abc"}, {})
        command = [sys.executable, "-m", "copycheck"]
        for args, expected in (
            (["snapshot", self.left, "--manifest", self.manifest], 0),
            (["verify", self.manifest, self.right], 1),
            (["compare", self.left, self.left], 2),
        ):
            result = subprocess.run(command + args, capture_output=True, check=False)
            self.assertEqual(result.returncode, expected, result.stderr)


if __name__ == "__main__":
    unittest.main()
