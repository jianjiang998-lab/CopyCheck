"""Temporary example folders that users can inspect in the file manager."""

import tempfile
from pathlib import Path

from .engine import Stamp, is_link

SAMPLES = {
    "Documents/Itinerary.txt": ("Train at 10:30", None),
    "Documents/Notes.txt": ("Meet at 5", "Meet at 6"),
    "Archive/Packing list.txt": (None, "Cable, camera, keys"),
    "Packing list.txt": ("Cable, camera, keys", None),
    "Receipts/Total.csv": ("item,total\nTrain,80", "item,total\nTrain,80"),
    "Photos/Index.txt": ("Trip, 2026", "Trip, 2026"),
    "Documents/Tickets.txt": ("Row 7", "Row 7"),
    "Backup log.txt": (None, "Completed"),
}


class Example:
    def __init__(self):
        self.root = Path(tempfile.mkdtemp(prefix="CopyCheck-")).resolve()
        self.source = self.root / "Original"
        self.backup = self.root / "Backup"
        self.files = {}
        self.directories = {self.root: Stamp.of(self.root.stat()).identity}
        try:
            for name, pair in SAMPLES.items():
                for folder, data in zip((self.source, self.backup), pair):
                    if data is not None:
                        self.add(folder / name, data)
        except OSError:
            self.cleanup()
            raise

    def add(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        for directory in path.parents:
            if directory in self.directories:
                break
            self.directories[directory] = Stamp.of(directory.stat()).identity
        with path.open("x", encoding="utf-8") as stream:
            stream.write(data)
        self.files[path] = Stamp.of(path.stat())

    def cleanup(self):
        # The inspector exposes these folders. Never recursively delete user additions.
        owned = set()
        for directory, identity in sorted(
            self.directories.items(), key=lambda item: len(item[0].parts)
        ):
            if directory != self.root and directory.parent not in owned:
                continue
            try:
                info = directory.lstat()
                if not is_link(info) and Stamp.of(info).identity == identity:
                    owned.add(directory)
            except OSError:
                continue
        for path, stamp in self.files.items():
            if path.parent in owned:
                try:
                    if Stamp.of(path.lstat()) == stamp:
                        path.unlink()
                except OSError:
                    continue
        for directory in sorted(owned, key=lambda path: len(path.parts), reverse=True):
            try:
                directory.rmdir()
            except OSError:
                # Keep folders with added or edited files, including files still in use.
                continue
