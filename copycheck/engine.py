"""Read-only, streaming verification. No GUI or third-party dependencies."""

from __future__ import annotations

import hashlib
import os
import stat
import time
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event
from typing import Literal

Mode = Literal["compare", "snapshot", "verify"]
Status = Literal["same", "missing", "changed", "extra", "unverified", "recorded"]
SYSTEM_FILES = {".ds_store", "thumbs.db", "desktop.ini"}
CHUNK = 1024 * 1024


class Cancelled(Exception):
    pass


class CheckError(ValueError):
    """User-correctable input problem with a localizable message key."""

    def __init__(self, key: str, detail: str = ""):
        self.key = key
        self.detail = detail
        super().__init__(key + (f" ({detail})" if detail else ""))


@dataclass(frozen=True, slots=True)
class Entry:
    size: int | None = None
    digest: str = ""
    error: str = ""


@dataclass(slots=True)
class Inventory:
    files: dict[str, Entry] = field(default_factory=dict)
    skipped: int = 0
    ignore_system: bool = False


@dataclass(slots=True)
class Row:
    path: str
    status: Status
    left: Entry | None
    right: Entry | None
    candidate: str = ""
    candidate_count: int = 0


@dataclass(slots=True)
class Result:
    mode: Mode
    origin: Path
    target: Path | None
    source: Inventory
    backup: Inventory | None
    rows: list[Row]
    elapsed: float

    @property
    def counts(self) -> Counter:
        return Counter(row.status for row in self.rows)

    @property
    def can_save(self) -> bool:
        return (
            self.mode != "verify"
            and bool(self.source.files)
            and all(entry.digest for entry in self.source.files.values())
        )

    @property
    def exit_code(self) -> int:
        counts = self.counts
        if counts["unverified"] or not self.source.files:
            return 2
        return int(any(counts[key] for key in ("missing", "changed", "extra")))


@dataclass(frozen=True, slots=True)
class Progress:
    phase: str
    side: int
    path: str
    files: int
    total_files: int
    done: int
    total: int


class Monitor:
    def __init__(self, cancel: Event | None, notify: Callable[[Progress], None] | None):
        self.cancel = cancel
        self.notify = notify
        self.last = 0.0
        self.total = self.done = self.files = self.total_files = 0

    def tick(self, phase: str, side: int, path: str, force: bool = False):
        if self.cancel and self.cancel.is_set():
            raise Cancelled()
        if self.notify and (force or time.monotonic() - self.last > 0.08):
            self.last = time.monotonic()
            self.notify(
                Progress(phase, side, path, self.files, self.total_files, self.done, self.total)
            )


@dataclass(frozen=True, slots=True)
class Stamp:
    device: int
    inode: int
    size: int
    modified: int
    changed: int

    @classmethod
    def of(cls, info: os.stat_result) -> Stamp:
        return cls(info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


@dataclass(slots=True)
class Tree:
    root: Path
    side: int
    inventory: Inventory
    stamps: dict[str, Stamp] = field(default_factory=dict)


def is_link(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def folder(path: Path) -> Path:
    path = path.expanduser()
    if not path.is_dir():
        raise CheckError("folder_required", str(path))
    return path.resolve(strict=True)


def overlaps(a: Path, b: Path) -> bool:
    # Path comparison alone misses differently cased ancestors on macOS.
    return (
        a.samefile(b)
        or any(a.samefile(parent) for parent in b.parents)
        or any(b.samefile(parent) for parent in a.parents)
    )


def io_error(exc: OSError) -> str:
    return f"read: {exc.strerror or type(exc).__name__}"


def index_tree(tree: Tree, monitor: Monitor, phase: str):
    pending = [""]
    inventory = tree.inventory
    monitor.tick(phase, tree.side, "", True)
    while pending:
        parent = pending.pop()
        try:
            with os.scandir(tree.root / parent) as entries:
                for item in entries:
                    path = f"{parent}/{item.name}" if parent else item.name
                    monitor.tick(phase, tree.side, path)
                    try:
                        # Windows DirEntry.stat may omit the file identity.
                        info = os.stat(item.path, follow_symlinks=False)
                    except OSError as exc:
                        inventory.files[path] = Entry(error=io_error(exc))
                        continue
                    if is_link(info):
                        inventory.files[path] = Entry(error="link")
                    elif stat.S_ISDIR(info.st_mode):
                        pending.append(path)
                    elif not stat.S_ISREG(info.st_mode):
                        inventory.files[path] = Entry(error="special")
                    elif inventory.ignore_system and item.name.casefold() in SYSTEM_FILES:
                        inventory.skipped += 1
                    else:
                        tree.stamps[path] = Stamp.of(info)
        except OSError as exc:
            if not parent:
                raise CheckError("unreadable_root", f"{tree.root} · {exc}") from exc
            inventory.files[parent] = Entry(error=io_error(exc))


def read_file(tree: Tree, path: str, stamp: Stamp, monitor: Monitor) -> Entry:
    full = tree.root / path
    changed = Entry(error="unstable")
    digest = hashlib.sha256()
    try:
        current = full.lstat()
        if is_link(current) or not stat.S_ISREG(current.st_mode) or Stamp.of(current) != stamp:
            return changed
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
        flags |= getattr(os, "O_NONBLOCK", 0)
        with os.fdopen(os.open(full, flags), "rb", buffering=0) as stream:
            if Stamp.of(os.fstat(stream.fileno())) != stamp:
                return changed
            remaining = stamp.size
            while remaining:
                block = stream.read(min(CHUNK, remaining))
                if not block:
                    return changed
                digest.update(block)
                remaining -= len(block)
                monitor.done += len(block)
                monitor.tick("hash", tree.side, path)
            if Stamp.of(os.fstat(stream.fileno())) != stamp:
                return changed
    except OSError as exc:
        return Entry(error=io_error(exc))
    return Entry(stamp.size, digest.hexdigest())


def recheck(tree: Tree, monitor: Monitor):
    # Catch a disconnect, replacement, insertion or deletion after hashing.
    final = Tree(tree.root, tree.side, Inventory(ignore_system=tree.inventory.ignore_system))
    index_tree(final, monitor, "recheck")
    files = tree.inventory.files
    for path in tree.stamps.keys() | final.stamps.keys():
        if tree.stamps.get(path) != final.stamps.get(path):
            files[path] = Entry(error="unstable")
    files.update(final.inventory.files)


def missing_or_blocked(files: dict[str, Entry], path: str) -> Entry | None:
    if path in files:
        return files[path]
    parent = path
    while "/" in parent:
        parent = parent.rsplit("/", 1)[0]
        if parent in files and files[parent].error:
            return Entry(error="blocked")
    return None


def compare(left: Inventory, right: Inventory | None) -> list[Row]:
    right_files = right.files if right else {}
    rows = []
    unmatched = defaultdict(list)
    for path in sorted(left.files.keys() | right_files.keys()):
        a = missing_or_blocked(left.files, path)
        b = missing_or_blocked(right_files, path)
        if (a and a.error) or (b and b.error):
            status = "unverified"
        elif right is None:
            status = "recorded"
        elif not a:
            status = "extra"
            unmatched["extra", b.size, b.digest].append(path)
        elif not b:
            status = "missing"
            unmatched["missing", a.size, a.digest].append(path)
        elif a == b:
            status = "same"
        else:
            status = "changed"
        rows.append(Row(path, status, a, b))

    for row in rows:
        if row.status in ("missing", "extra"):
            opposite = "extra" if row.status == "missing" else "missing"
            entry = row.left or row.right
            candidates = unmatched.get((opposite, entry.size, entry.digest))
            if candidates:
                row.candidate = candidates[0]
                row.candidate_count = len(candidates)
    return rows


def run(
    mode: Mode,
    origin: Path,
    target: Path | None = None,
    *,
    ignore_system: bool = False,
    cancel: Event | None = None,
    notify: Callable[[Progress], None] | None = None,
) -> Result:
    from .reports import load_manifest

    start = time.monotonic()
    monitor = Monitor(cancel, notify)
    trees = []
    if mode == "verify":
        monitor.tick("manifest", 0, "", True)
        origin = origin.expanduser().resolve()
        source = load_manifest(origin)
        ignore_system = source.ignore_system
    elif mode in ("compare", "snapshot"):
        origin = folder(origin)
        source = Inventory(ignore_system=ignore_system)
        trees.append(Tree(origin, 0, source))
    else:
        raise CheckError("bad_mode")

    backup = None
    if mode != "snapshot":
        if not target:
            raise CheckError("folder_required")
        target = folder(target)
        if mode == "compare" and overlaps(origin, target):
            raise CheckError("overlap")
        backup = Inventory(ignore_system=ignore_system)
        trees.append(Tree(target, 1, backup))

    for tree in trees:
        index_tree(tree, monitor, "scan")
        monitor.total_files += len(tree.stamps)
        monitor.total += sum(item.size for item in tree.stamps.values())
    for tree in trees:
        monitor.tick("hash", tree.side, "", True)
        for path, stamp in tree.stamps.items():
            monitor.tick("hash", tree.side, path)
            tree.inventory.files[path] = read_file(tree, path, stamp, monitor)
            monitor.files += 1
    for tree in trees:
        recheck(tree, monitor)
    monitor.tick("finish", 0, "", True)
    rows = compare(source, backup)
    monitor.tick("finish", 0, "")
    return Result(mode, origin, target, source, backup, rows, time.monotonic() - start)
