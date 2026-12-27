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

Mode = Literal["compare", "snapshot", "verify", "duplicates"]
Status = Literal["same", "missing", "changed", "extra", "unverified", "recorded", "duplicate"]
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
    identity: tuple[int, int] | None = None


@dataclass(frozen=True, slots=True)
class DuplicateGroup:
    number: int
    size: int
    paths: tuple[str, ...]

    @property
    def repeated_bytes(self) -> int:
        return (len(self.paths) - 1) * self.size


@dataclass(slots=True)
class Row:
    path: str
    status: Status
    left: Entry | None
    right: Entry | None
    candidates: tuple[str, ...] = ()
    group: DuplicateGroup | None = None

    @property
    def candidate(self) -> str:
        return self.candidates[0] if self.candidates else ""

    @property
    def candidate_count(self) -> int:
        return len(self.candidates)


@dataclass(slots=True)
class Result:
    mode: Mode
    origin: Path
    target: Path | None
    source: Inventory
    backup: Inventory | None
    rows: list[Row]
    elapsed: float
    groups: tuple[DuplicateGroup, ...] = ()
    min_bytes: int = 1

    @property
    def repeated_bytes(self) -> int:
        return sum(group.repeated_bytes for group in self.groups)

    @property
    def counts(self) -> Counter:
        return Counter(row.status for row in self.rows)

    @property
    def can_save(self) -> bool:
        return (
            self.mode not in ("verify", "duplicates")
            and bool(self.source.files)
            and all(entry.digest and not entry.error for entry in self.source.files.values())
        )

    @property
    def exit_code(self) -> int:
        counts = self.counts
        if self.mode == "duplicates":
            return 2 if counts["unverified"] else int(bool(self.groups))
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
    def __init__(
        self,
        cancel: Event | None,
        notify: Callable[[Progress], None] | None,
        pause: Event | None = None,
    ):
        self.cancel = cancel
        self.pause = pause
        self.paused_seconds = 0.0
        self.notify = notify
        self.last = 0.0
        self.total = self.done = self.files = self.total_files = 0

    def tick(self, phase: str, side: int, path: str, force: bool = False):
        if self.cancel and self.cancel.is_set():
            raise Cancelled()
        if self.pause and self.pause.is_set():
            began = time.monotonic()
            while self.pause.is_set():
                if self.cancel is None:
                    time.sleep(0.05)
                elif self.cancel.wait(0.05):
                    raise Cancelled()
            self.paused_seconds += time.monotonic() - began
            force = True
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

    @property
    def identity(self) -> tuple[int, int]:
        return self.device, self.inode

    @classmethod
    def of(cls, info: os.stat_result) -> Stamp:
        return cls(info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


@dataclass(slots=True)
class Tree:
    root: Path
    side: int
    inventory: Inventory
    stamps: dict[str, Stamp] = field(default_factory=dict)
    directories: dict[str, Stamp] = field(default_factory=dict)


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
    pending = [("", tree.inventory.identity)]
    inventory = tree.inventory
    monitor.tick(phase, tree.side, "", True)
    while pending:
        parent, expected = pending.pop()
        directory = tree.root / parent
        monitor.tick(phase, tree.side, parent)
        try:
            info = directory.lstat()
            stamp = Stamp.of(info)
            if is_link(info) or not stat.S_ISDIR(info.st_mode) or stamp.identity != expected:
                if not parent:
                    raise CheckError("root_changed", str(tree.root))
                inventory.files[parent] = Entry(error="unstable")
                continue
            if phase == "recheck":
                tree.directories[parent] = stamp
            with os.scandir(directory) as entries:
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
                        pending.append((path, (info.st_dev, info.st_ino)))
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


def unchanged_file(path: Path, stamp: Stamp) -> bool:
    info = path.lstat()
    return not is_link(info) and stat.S_ISREG(info.st_mode) and Stamp.of(info) == stamp


def read_file(tree: Tree, path: str, stamp: Stamp, monitor: Monitor) -> Entry:
    full = tree.root / path
    changed = Entry(error="unstable")
    digest = hashlib.sha256()
    try:
        if not unchanged_file(full, stamp):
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
    inventory = Inventory(
        ignore_system=tree.inventory.ignore_system, identity=tree.inventory.identity
    )
    final = Tree(tree.root, tree.side, inventory)
    index_tree(final, monitor, "recheck")
    tree.directories = final.directories
    files = tree.inventory.files
    for path in tree.stamps.keys() | final.stamps.keys():
        monitor.tick("recheck", tree.side, path)
        if tree.stamps.get(path) != final.stamps.get(path):
            files[path] = Entry(error="unstable")
    files.update(final.inventory.files)


def changed_directories(tree: Tree, monitor: Monitor):
    # One root can change while we are checking the other root.
    for path, stamp in tree.directories.items():
        monitor.tick("recheck", tree.side, path)
        try:
            current = (tree.root / path).lstat()
            if not is_link(current) and Stamp.of(current) == stamp:
                continue
        except OSError:
            pass
        yield path


def mark_shared_files(source: Tree, backup: Tree):
    # Hard links can have different names but still share all writes.
    identities = {s.identity for s in source.stamps.values() if s.inode}
    for path, stamp in backup.stamps.items():
        entry = backup.inventory.files[path]
        if stamp.identity in identities and not entry.error:
            backup.inventory.files[path] = Entry(entry.size, entry.digest, "shared")


def missing_or_blocked(files: dict[str, Entry], path: str) -> Entry | None:
    if path in files:
        return files[path]
    parent = path
    while "/" in parent:
        parent = parent.rsplit("/", 1)[0]
        if parent in files and files[parent].error:
            return Entry(error="blocked")
    return None


def compare(left: Inventory, right: Inventory | None, monitor: Monitor | None = None) -> list[Row]:
    monitor = monitor or Monitor(None, None)
    right_files = right.files if right else {}
    rows = []
    unmatched = defaultdict(list)
    for path in sorted(left.files.keys() | right_files.keys()):
        monitor.tick("finish", 0, path)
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

    groups = {key: tuple(paths) for key, paths in unmatched.items()}
    for row in rows:
        if row.status in ("missing", "extra"):
            opposite = "extra" if row.status == "missing" else "missing"
            entry = row.left or row.right
            row.candidates = groups.get((opposite, entry.size, entry.digest), ())
    return rows


def duplicate_candidates(tree: Tree, minimum: int, monitor: Monitor) -> list[str]:
    """Only distinct, equally sized files can contribute a repeated copy.

    Keep every stamp for the final recheck, including paths skipped here.
    """
    seen = set()
    sizes = Counter()
    eligible = []
    for path in sorted(tree.stamps):
        monitor.tick("scan", 0, path)
        stamp = tree.stamps[path]
        tree.inventory.files[path] = Entry(stamp.size)
        if stamp.size < minimum:
            continue
        if stamp.inode:
            if stamp.identity in seen:
                continue
            seen.add(stamp.identity)
        eligible.append(path)
        sizes[stamp.size] += 1
    return [path for path in eligible if sizes[tree.stamps[path].size] > 1]


def duplicate_rows(source: Inventory, monitor: Monitor):
    by_content = defaultdict(list)
    errors = []
    for path, entry in source.files.items():
        monitor.tick("finish", 0, path)
        if entry.error:
            errors.append(Row(path, "unverified", entry, None))
        elif entry.digest:
            by_content[entry.size, entry.digest].append(path)
    # Keep one tuple per group, even when many files have identical content.
    matches = [(size, paths) for (size, _), paths in by_content.items() if len(paths) > 1]
    matches.sort(key=lambda item: (-item[0] * (len(item[1]) - 1), item[1][0]))
    rows, groups = [], []
    for number, (size, paths) in enumerate(matches, 1):
        group = DuplicateGroup(number, size, tuple(paths))
        groups.append(group)
        for path in paths:
            monitor.tick("finish", 0, path)
            rows.append(Row(path, "duplicate", source.files[path], None, group=group))
    rows.extend(sorted(errors, key=lambda row: row.path))
    return rows, tuple(groups)


def run(
    mode: Mode,
    origin: Path,
    target: Path | None = None,
    *,
    ignore_system: bool = False,
    cancel: Event | None = None,
    notify: Callable[[Progress], None] | None = None,
    pause: Event | None = None,
    min_bytes: int = 1,
) -> Result:
    from .reports import load_manifest

    start = time.monotonic()
    monitor = Monitor(cancel, notify, pause)
    if type(min_bytes) is not int or min_bytes < 1 or (mode != "duplicates" and min_bytes != 1):
        raise CheckError("bad_minimum")
    trees = []
    if mode == "verify":
        monitor.tick("manifest", 0, "", True)
        origin = origin.expanduser().resolve()
        source = load_manifest(origin, cancel=cancel)
        ignore_system = source.ignore_system
    elif mode in ("compare", "snapshot", "duplicates"):
        origin = folder(origin)
        source = Inventory(ignore_system=ignore_system, identity=Stamp.of(origin.stat()).identity)
        trees.append(Tree(origin, 0, source))
    else:
        raise CheckError("bad_mode")

    backup = None
    if mode in ("duplicates", "snapshot") and target is not None:
        raise CheckError("bad_mode")
    if mode in ("compare", "verify"):
        if not target:
            raise CheckError("folder_required")
        target = folder(target)
        if mode == "compare" and overlaps(origin, target):
            raise CheckError("overlap")
        backup = Inventory(ignore_system=ignore_system, identity=Stamp.of(target.stat()).identity)
        trees.append(Tree(target, 1, backup))

    batches = []
    for tree in trees:
        index_tree(tree, monitor, "scan")
        paths = (
            duplicate_candidates(tree, min_bytes, monitor)
            if mode == "duplicates"
            else tree.stamps.keys()
        )
        batches.append((tree, paths))
        monitor.total_files += len(paths)
        monitor.total += sum(tree.stamps[path].size for path in paths)
    for tree, paths in batches:
        monitor.tick("hash", tree.side, "", True)
        for path in paths:
            stamp = tree.stamps[path]
            monitor.tick("hash", tree.side, path)
            tree.inventory.files[path] = read_file(tree, path, stamp, monitor)
            monitor.files += 1
    # A pause after hashing can leave the first rechecked paths stale. Repeat
    # the final metadata pass if the user paused during it or while grouping.
    while True:
        paused_before = monitor.paused_seconds
        for tree in trees:
            recheck(tree, monitor)
        monitor.tick("finish", 0, "", True)
        if mode == "compare":
            mark_shared_files(*trees)
        rows, groups = summarize(mode, source, backup, monitor)
        if final_check(trees, monitor):
            # Drop stale duplicate groups and possible moves as well as matches.
            rows, groups = summarize(mode, source, backup, monitor)
        monitor.tick("finish", 0, "")
        if paused_before == monitor.paused_seconds:
            break
    elapsed = time.monotonic() - start - monitor.paused_seconds
    return Result(mode, origin, target, source, backup, rows, elapsed, groups, min_bytes)


def summarize(mode: Mode, source: Inventory, backup: Inventory | None, monitor: Monitor):
    if mode == "duplicates":
        return duplicate_rows(source, monitor)
    return compare(source, backup, monitor), ()


def final_check(trees: list[Tree], monitor: Monitor) -> bool:
    """Check for late edits without reading file contents a second time."""
    changed = False
    for tree in trees:
        # Writing an existing file can leave the directory timestamp unchanged.
        # Include size-only candidates, whose edits can invalidate a duplicate scan.
        files = tree.inventory.files
        for path, stamp in tree.stamps.items():
            monitor.tick("finish", tree.side, path)
            if files[path].error:
                continue
            try:
                if unchanged_file(tree.root / path, stamp):
                    continue
                files[path] = Entry(error="unstable")
            except OSError as exc:
                files[path] = Entry(error=io_error(exc))
            changed = True
    for tree in trees:
        if next(changed_directories(tree, monitor), None) is not None:
            changed = True
            # Retry once to identify late additions and removals. Never loop on a busy folder.
            recheck(tree, monitor)
            for path in changed_directories(tree, monitor):
                tree.inventory.files[path or "."] = Entry(error="unstable")
    return changed
