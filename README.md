<p align="center"><img src="copycheck/logo.png" width="78" alt=""></p>

<h1 align="center">CopyCheck</h1>

<p align="center">Verify a folder copy now. Recheck it later with the original drive unplugged.</p>

<p align="center">
  <a href="https://github.com/jianjiang998-lab/CopyCheck/releases/latest"><strong>Download the desktop app</strong></a> ·
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="#command-line">Command line</a>
</p>

CopyCheck reads both folders locally and compares each file by relative path, byte count and SHA-256. It identifies missing, changed, extra and unreadable files, including changes that leave the file size unchanged. You can also scan a single folder for identical files with different names. No account, server, AI model or internet connection is needed.

![Drop a source folder and a backup folder into CopyCheck](assets/home.png)

## Try it in a minute

1. Get the archive for your computer from [Releases](https://github.com/jianjiang998-lab/CopyCheck/releases/latest). Extract it fully. On a Mac, choose `universal2` for Intel or Apple silicon, or the smaller `arm64` download for Apple silicon. Open `CopyCheck.app`. On Windows x64 open `CopyCheck.exe` inside the folder. On Linux x64 run `./CopyCheck/CopyCheck` from the extraction directory.
2. Click **Try an example**. The app creates two tiny temporary folders and runs the real comparison. Open `Documents/Notes.txt` to see why two nine-byte files differ. Find the two entries for `Packing list.txt` to see a possible move.
3. Click **Exit example**, then choose or drop your own folders. Select equivalent roots, e.g. `Photos` on each drive. Pause edits and sync activity, and download any cloud placeholders first.
4. Choose **Compare**. Filter by status, search paths, or sort columns. Double-click a row for file locations, sizes, hashes and read errors. **Export CSV** includes every row, even when a filter is active.

The standalone downloads include the runtime. The Windows build has no publisher certificate. You can also [run from source](#run-or-build-from-source).

### First launch on macOS

The current Mac downloads are ad-hoc signed and have no Apple notarization. Use the [releases in this repository](https://github.com/jianjiang998-lab/CopyCheck/releases).

1. In Terminal, type `shasum -a 256` followed by a space. Drag the downloaded ZIP into the window and press Return.
2. Compare the result with the entry for that filename in the same release’s `SHA256SUMS.txt`. A match confirms the file agrees with the published checksum. It cannot establish that the software is safe.
3. Stop if the checksum differs or macOS reports damage or malware. If the only issue is an unidentified developer and you trust the source, see [Apple’s guidance](https://support.apple.com/en-us/102445). Leave system security protections enabled.

## Reading the result

![Example comparison showing two missing files, one changed file and two extras](assets/desktop.png)

When the results contain both matches and issues, choose **Review** to hide matches. Press `⌘ F` on Mac or `Ctrl F` on Windows and Linux to search paths. Press `Esc` to clear filters. Press Return on a selected row or click its arrow to inspect the file. During a scan or export, `Esc` requests cancellation.

| Status | Meaning |
| --- | --- |
| Match | Path, size and SHA-256 match. |
| Missing | The source path was absent from the backup. |
| Changed | The backup has the same path with different contents. |
| Extra | Only the backup contains this path. |
| Unchecked | A read failed, a file changed during the scan, or a link or special file was encountered. Inspect the row and check again. |

A missing file and an extra file with identical content receive a **possible move** hint. Both rows stay visible. When there are multiple candidates, select any path in the inspector and open its location. CSV reports include the first candidate and the total count. The app leaves copying, renaming and deletion to you.

### Export a short list

To make a list of photos to copy again, select **Missing**, choose **Images** under **All types**, then search for a folder name and sort the list. File types are based on extensions. The filters leave the scan and manifest intact.

- **More exports** saves the current rows in their displayed order as CSV or HTML, or exports all results as HTML. Open the standalone HTML file offline and expand a row for sizes and checksums. Review filenames and possible move hints before sharing.
- **Pause** and **Resume** work within the current scan. Allow time for pending disk reads to finish. You can stop a paused scan. Stopping or quitting discards progress.

### Find duplicates in a folder

![Four groups of duplicate files in the example](assets/duplicates.png)

1. Choose **Duplicates** and drop a folder, or choose **Try an example**.
2. Set a minimum size, such as 100 MB for large videos, or keep all nonempty files. Choose **Find duplicates**. Only files with a size match are read for SHA-256. Filenames and extensions can differ.
3. The largest groups by repeated bytes appear first. Double-click to locate other copies. Only duplicate files and unchecked items are listed. CopyCheck never moves or deletes your files.

Three identical 10 MB files count as 20 MB repeated, allowing for one copy per group. Hard links count once when the filesystem exposes a stable file identity. Compression and shared storage blocks can change actual disk usage. Some copies may be intentional backups. A duplicate scan cannot produce a complete manifest.

### Check a drive again later

Use **Save manifest** after a comparison or **Create manifest** with just the source folder. Save the JSON outside the scanned folders, preferably on a separate drive. **Verify manifest** compares it to a current backup with the original offline.

A manifest describes the **source**, even if the backup differs. Empty sources and sources with unchecked entries cannot produce a manifest. It stores relative names, sizes, hashes, scan settings and creation time. Keep it private if filenames are sensitive. Its internal checksum detects accidental edits. It does not authenticate the author or store recoverable file contents.

### What is covered

- During a two-folder comparison, a hard link shared across the two trees is marked **Unchecked**. Editing either name would also change the other. Manifests store content hashes and cannot determine whether the original still shares that file.
- Comparisons and snapshots include all regular files, including hidden and zero-byte files. **Skip system files** optionally excludes only `.DS_Store`, `Thumbs.db` and `desktop.ini`, case-insensitively. Verification uses the saved setting.
- Exact case-sensitive relative paths. Differences in Unicode representation can appear as missing and extra pairs across file systems. Empty directories, file permissions, timestamps, resource forks, extended attributes and alternate data streams are outside the content check.
- Reads use 1 MiB chunks. Memory also scales with file count. The scanner checks file identity, size and timestamps, inventories each folder again after hashing and checks file metadata again after grouping the results. Late edits are marked **Unchecked**. The scanner retries once if a directory listing changes during the final check. A live scan cannot freeze a changing filesystem. Stop writes and repeat if files were being edited.
- Export outside the scanned folders. Large exports run in the background. Stopping an export before it finishes writing keeps the existing report intact. CSV uses UTF-8 with a BOM and escapes formula-like cells with an apostrophe. For later verification, use JSON.
- Before removing originals, review unchecked items, exclusions and differences, and test a restore of important files.

## Command line

The core and CLI need only Python 3.11 or newer. Run from the repository root. Choose new output names for each run.

```sh
python -m copycheck compare "/path/Photos" "/backup/Photos" --csv review.csv
python -m copycheck snapshot "/path/Photos" --manifest photos.json
python -m copycheck verify photos.json "/backup/Photos" --review-only --html changes.html
python -m copycheck duplicates "/path/Downloads" --min-bytes 1000000 --csv copies.csv --html copies.html
```

All commands support `--csv`, `--html` and `--quiet` for a summary. With `compare` or `verify`, `--review-only` excludes matches from both reports. A manifest saved via `compare --manifest` still covers the full source. Use `--ignore-system` with `compare`, `snapshot` or `duplicates`. The inclusive `--min-bytes` threshold for duplicates defaults to 1 and requires a positive integer.

Exit codes are `0` for a complete match, successful snapshot or no duplicates, `1` for differences or duplicates, `2` for incomplete checks, invalid inputs or output errors, and `130` for interruption. The CLI refuses to overwrite output files.

## Run or build from source

### Develop on macOS or Linux

Use Python 3.11 and run `make` in the repository root for the command list. Development, testing and local builds work without an Apple Developer Program membership. To work on the engine alone, run `make test-core` with just Python.

```sh
make setup
make run
make test
make package
```

Setup installs dependencies into a local `.venv` over the network. Use `make setup PYTHON=python3.11` to select an interpreter. After editing, run `make run` to try your change. Close the window and run `make test` for the full suite and offline example. Use `make package` only when you need a standalone build. It does not submit anything to Apple or publish files.

Start with **Try an example**. Compare the files created in `copycheck/example.py` with the checks in `copycheck/engine.py`. For engine changes, reproduce the problem in a temporary directory in `tests/test_engine.py`. See `copycheck/gui.py` for the UI, `copycheck/reports.py` and `copycheck/html_report.py` for exports and `tests/test_gui.py` for desktop tests.

### Use Python directly

Without Make, use Python 3.11 or newer. On Windows replace the `source` line with `.venv\Scripts\activate`.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install ".[desktop]"
python -m copycheck.gui
python -m unittest discover -s tests -v
```

For a standalone package, install `python -m pip install ".[desktop,build]"` and run `python build_desktop.py` on the target OS. On macOS, use a universal2 Python from python.org and `python build_desktop.py --universal2` for a dual-architecture build. The script runs an offline end-to-end example in the packaged executable before archiving it in `dist/`. Linux requires a graphical desktop and the system libraries used by Qt.

If you find an issue, include your OS, app version and a small invented folder layout in a [bug report](https://github.com/jianjiang998-lab/CopyCheck/issues). Keep personal filenames, reports and manifests private.

[MIT license](LICENSE) · [Desktop component notices](licenses/NOTICES.txt)
