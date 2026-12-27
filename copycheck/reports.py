"""Portable inventories and reviewable reports. Never use a manifest path for I/O."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import tempfile
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path, PureWindowsPath
from threading import Event

from .engine import CHUNK, Cancelled, CheckError, Entry, Inventory, Result, Stamp

FORMAT = "copycheck-sha256-v1"


def timestamp() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def check_cancelled(cancel: Event | None):
    if cancel and cancel.is_set():
        raise Cancelled()


def checksum(data: dict, cancel: Event | None = None) -> str:
    # Preserve the v1 canonical representation without a second full JSON string.
    digest = hashlib.sha256()
    encoder = json.JSONEncoder(sort_keys=True, separators=(",", ":"))
    for piece in encoder.iterencode(data):
        check_cancelled(cancel)
        digest.update(piece.encode("ascii"))
    return digest.hexdigest()


def unique_keys(pairs):
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise CheckError("invalid")
        fields[key] = value
    return fields


def valid_path(path: str) -> bool:
    return (
        isinstance(path, str)
        and "\0" not in path
        and not PureWindowsPath(path).drive
        and not path.startswith("\\")
        and all(part not in ("", ".", "..") for part in path.replace("\\", "/").split("/"))
    )


def load_manifest(path: Path, *, cancel: Event | None = None) -> Inventory:
    if not path.is_file():
        raise CheckError("manifest_required", str(path))
    try:
        check_cancelled(cancel)
        with path.open(encoding="utf-8-sig") as stream:
            stamp = Stamp.of(os.fstat(stream.fileno()))
            data = json.load(stream, object_pairs_hook=unique_keys)
        if Stamp.of(path.stat()) != stamp:
            raise CheckError("unstable")
        if data["format"] != FORMAT:
            raise CheckError("version")
        if data.pop("checksum") != checksum(data, cancel):
            raise CheckError("corrupt")
        items = data["files"]
        if not isinstance(items, list) or not items or type(data["ignore_system"]) is not bool:
            raise CheckError("invalid")
        inventory = Inventory(ignore_system=data["ignore_system"], identity=stamp.identity)
        for item in items:
            check_cancelled(cancel)
            name, size, digest = item["path"], item["bytes"], item["sha256"]
            if (
                not valid_path(name)
                or name in inventory.files
                or type(size) is not int
                or not 0 <= size <= 2**63 - 1
                or not re.fullmatch("[0-9a-f]{64}", digest)
            ):
                raise CheckError("invalid")
            inventory.files[name] = Entry(size, digest)
        for name in inventory.files:
            while "/" in name:
                name = name.rsplit("/", 1)[0]
                if name in inventory.files:
                    raise CheckError("invalid")
        return inventory
    except CheckError:
        raise
    except (KeyError, TypeError, ValueError, RecursionError) as exc:
        raise CheckError("invalid") from exc


def check_destination(path: Path, result: Result) -> Path:
    path = path.expanduser().absolute()
    parent = path.parent.resolve(strict=True)
    if not parent.is_dir():
        raise NotADirectoryError(str(parent))
    dest = parent / path.name
    if dest.is_symlink() or dest.is_dir():
        raise CheckError("unsafe_output", str(dest))
    # Compare against scan-time identities even if a drive was unplugged or a folder moved.
    parents = {Stamp.of(ancestor.stat()).identity for ancestor in dest.parents}
    roots = [(result.origin, result.source)] if result.mode != "verify" else []
    if result.target:
        roots.append((result.target, result.backup))
    for root, inventory in roots:
        if dest.is_relative_to(root) or inventory.identity in parents:
            raise CheckError("outside")
    if result.mode == "verify" and (
        dest == result.origin
        or (dest.exists() and Stamp.of(dest.stat()).identity == result.source.identity)
    ):
        raise CheckError("unsafe_output", str(dest))
    return dest


@contextmanager
def output(path: Path, result: Result, replace: bool, encoding="utf-8", cancel=None):
    dest = check_destination(path, result)
    previous = Stamp.of(dest.lstat()) if dest.exists() else None
    if previous and not replace:
        raise FileExistsError(str(dest))
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", dir=dest.parent, prefix=".copycheck-", encoding=encoding, newline="", delete=False
        ) as stream:
            temporary = Path(stream.name)
            yield stream
            stream.flush()
            os.fsync(stream.fileno())
        check_cancelled(cancel)
        if previous:
            if previous != Stamp.of(dest.lstat()):
                raise CheckError("output_changed", str(dest))
            os.replace(temporary, dest)
        else:
            install_new(temporary, dest, cancel=cancel)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def install_new(temporary: Path, dest: Path, *, cancel: Event | None = None):
    # Avoid clobbering a concurrent writer. FAT/exFAT do not support hard links.
    try:
        os.link(temporary, dest)
    except FileExistsError:
        raise
    except OSError:
        check_cancelled(cancel)
        created = None
        try:
            with temporary.open("rb") as source, dest.open("xb") as target:
                created = os.fstat(target.fileno())
                while block := source.read(CHUNK):
                    check_cancelled(cancel)
                    target.write(block)
                target.flush()
                os.fsync(target.fileno())
                check_cancelled(cancel)
                if not os.path.samestat(created, dest.lstat()):
                    raise CheckError("output_changed", str(dest))
        except BaseException:
            # Close the handle first on Windows. A different writer may have
            # replaced this path while the fallback copy was in progress.
            if created is not None:
                try:
                    if os.path.samestat(created, dest.lstat()):
                        dest.unlink()
                except FileNotFoundError:
                    pass
            raise


def save_manifest(path: Path, result: Result, replace=False, *, cancel=None):
    if not result.can_save:
        raise CheckError("incomplete")
    with output(path, result, replace, cancel=cancel) as stream:
        files = []
        for name, entry in sorted(result.source.files.items()):
            check_cancelled(cancel)
            if not valid_path(name):
                raise CheckError("unsupported_path", name)
            files.append({"path": name, "bytes": entry.size, "sha256": entry.digest})
        data = {
            "format": FORMAT,
            "created": timestamp(),
            "ignore_system": result.source.ignore_system,
            "files": files,
        }
        data["checksum"] = checksum(data, cancel)
        for piece in json.JSONEncoder(indent=2).iterencode(data):
            check_cancelled(cancel)
            stream.write(piece)
        stream.write("\n")


def fields(entry: Entry | None):
    if entry is None:
        return None, "", ""
    return entry.size, entry.digest, entry.error


def safe_cell(value):
    if not isinstance(value, str):
        return value
    text = value.encode("utf-8", "backslashreplace").decode("utf-8")
    return (
        "'" + text
        if text.lstrip().startswith(("=", "-", "+", "@")) or text.startswith(("\t", "\r", "\n"))
        else text
    )


def save_csv(path: Path, result: Result, replace=False, *, cancel=None, rows=None):
    with output(path, result, replace, encoding="utf-8-sig", cancel=cancel) as stream:
        writer = csv.writer(stream)
        records = result.rows if rows is None else rows
        if result.mode == "duplicates":
            writer.writerow(
                [
                    "group",
                    "copies",
                    "relative_path",
                    "bytes",
                    "sha256",
                    "error",
                    "min_bytes",
                    "ignore_system",
                ]
            )
            for row in records:
                check_cancelled(cancel)
                group = row.group
                values = (
                    group.number if group else "",
                    len(group.paths) if group else "",
                    row.path,
                    *fields(row.left),
                    result.min_bytes,
                    result.source.ignore_system,
                )
                writer.writerow([safe_cell(value) for value in values])
            return
        writer.writerow(
            [
                "status",
                "relative_path",
                "source_bytes",
                "source_sha256",
                "source_error",
                "backup_bytes",
                "backup_sha256",
                "backup_error",
                "possible_move",
                "candidate_count",
                "ignore_system",
            ]
        )
        for row in records:
            check_cancelled(cancel)
            values = (
                row.status,
                row.path,
                *fields(row.left),
                *fields(row.right),
                row.candidate,
                row.candidate_count,
                result.source.ignore_system,
            )
            writer.writerow([safe_cell(value) for value in values])
