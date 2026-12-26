"""Portable inventories and reviewable reports. Never use a manifest path for I/O."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import tempfile
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path, PureWindowsPath

from .engine import CheckError, Entry, Inventory, Result

FORMAT = "copycheck-sha256-v1"


def timestamp() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def checksum(data: dict) -> str:
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("ascii")
    return hashlib.sha256(encoded).hexdigest()


def valid_path(path: str) -> bool:
    return (
        isinstance(path, str)
        and "\0" not in path
        and not PureWindowsPath(path).drive
        and not path.startswith("\\")
        and all(part not in ("", ".", "..") for part in path.replace("\\", "/").split("/"))
    )


def load_manifest(path: Path) -> Inventory:
    if not path.is_file():
        raise CheckError("manifest_required", str(path))
    try:
        with path.open(encoding="utf-8-sig") as stream:
            data = json.load(stream)
        if data["format"] != FORMAT:
            raise CheckError("version")
        if data.pop("checksum") != checksum(data):
            raise CheckError("corrupt")
        items = data["files"]
        if not isinstance(items, list) or not items or type(data["ignore_system"]) is not bool:
            raise CheckError("invalid")
        inventory = Inventory(ignore_system=data["ignore_system"])
        for item in items:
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
        return inventory
    except (KeyError, TypeError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise CheckError("invalid") from exc


def check_destination(path: Path, result: Result) -> Path:
    path = path.expanduser().absolute()
    parent = path.parent.resolve(strict=True)
    dest = parent / path.name
    if dest.is_symlink() or dest.is_dir():
        raise CheckError("unsafe_output", str(dest))
    # samefile catches aliases on case-insensitive volumes.
    roots = [result.origin] if result.mode != "verify" else []
    if result.target:
        roots.append(result.target)
    for root in roots:
        if any(root.samefile(ancestor) for ancestor in dest.parents):
            raise CheckError("outside")
    if result.mode == "verify" and dest.exists() and dest.samefile(result.origin):
        raise CheckError("unsafe_output", str(dest))
    return dest


@contextmanager
def output(path: Path, result: Result, replace: bool, encoding="utf-8"):
    dest = check_destination(path, result)
    if dest.exists() and not replace:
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
        if replace:
            os.replace(temporary, dest)
        else:
            install_new(temporary, dest)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def install_new(temporary: Path, dest: Path):
    # Avoid clobbering a concurrent writer. FAT/exFAT do not support hard links.
    try:
        os.link(temporary, dest)
    except FileExistsError:
        raise
    except OSError:
        with temporary.open("rb") as source, dest.open("xb") as target:
            try:
                shutil.copyfileobj(source, target)
                target.flush()
                os.fsync(target.fileno())
            except BaseException:
                target.close()
                dest.unlink(missing_ok=True)
                raise


def save_manifest(path: Path, result: Result, replace=False):
    if not result.can_save:
        raise CheckError("incomplete")
    files = []
    for name, entry in sorted(result.source.files.items()):
        if not valid_path(name):
            raise CheckError("unsupported_path", name)
        files.append({"path": name, "bytes": entry.size, "sha256": entry.digest})
    data = {
        "format": FORMAT,
        "created": timestamp(),
        "ignore_system": result.source.ignore_system,
        "files": files,
    }
    data["checksum"] = checksum(data)
    with output(path, result, replace) as stream:
        json.dump(data, stream, indent=2)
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


def save_csv(path: Path, result: Result, replace=False):
    with output(path, result, replace, encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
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
        for row in result.rows:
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
