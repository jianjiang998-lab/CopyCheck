"""Command-line interface, intentionally independent of the desktop runtime."""

import argparse
import sys
from pathlib import Path

from . import __version__
from .engine import CheckError, run
from .reports import check_destination, save_csv, save_manifest


def parser():
    app = argparse.ArgumentParser(prog="copycheck", description="Offline SHA-256 file verification")
    app.add_argument("--version", action="version", version=__version__)
    commands = app.add_subparsers(dest="mode", required=True)
    for mode, help_text in (
        ("compare", "Check a folder against its backup"),
        ("snapshot", "Save checksums for a folder"),
        ("verify", "Check a backup against a saved manifest"),
    ):
        cmd = commands.add_parser(mode, help=help_text)
        cmd.add_argument("origin", type=Path, metavar="MANIFEST" if mode == "verify" else "SOURCE")
        if mode != "snapshot":
            cmd.add_argument("target", type=Path, metavar="BACKUP")
        if mode != "verify":
            cmd.add_argument(
                "--ignore-system",
                action="store_true",
                help="Skip .DS_Store, Thumbs.db and desktop.ini",
            )
            cmd.add_argument(
                "--manifest",
                type=Path,
                required=mode == "snapshot",
                help="Write a source inventory outside the scanned folders",
            )
        cmd.add_argument("--csv", type=Path, help="Write all results to a new CSV")
        cmd.add_argument("--quiet", action="store_true", help="Print only the summary")
    return app


def main():
    args = parser().parse_args()
    manifest = getattr(args, "manifest", None)
    try:
        if (
            manifest
            and args.csv
            and manifest.expanduser().resolve() == args.csv.expanduser().resolve()
        ):
            raise CheckError("distinct_output_paths_required")
        result = run(
            args.mode,
            args.origin,
            getattr(args, "target", None),
            ignore_system=getattr(args, "ignore_system", False),
        )
        if not args.quiet:
            for row in result.rows:
                if row.status in ("same", "recorded"):
                    continue
                extra = [
                    f"{side}: {entry.error}"
                    for side, entry in (("source", row.left), ("backup", row.right))
                    if entry and entry.error
                ]
                if row.candidate:
                    extra.append(f"possible move: {row.candidate!r} ({row.candidate_count})")
                print(f"{row.status:12} {row.path!r}", " · ".join(extra))
        counts = "  ".join(f"{key}={value}" for key, value in sorted(result.counts.items()))
        skipped = result.source.skipped + (result.backup.skipped if result.backup else 0)
        print(f"{counts or 'no files'}  skipped={skipped}  {result.elapsed:.2f}s")
        if not result.source.files:
            print("No source files to verify.", file=sys.stderr)
        # Check both output paths before installing either file.
        for requested in (args.csv, manifest):
            if requested:
                destination = check_destination(requested, result)
                if destination.exists():
                    raise FileExistsError(str(destination))
        if args.csv:
            save_csv(args.csv, result)
        if manifest:
            save_manifest(manifest, result)
        return result.exit_code
    except FileExistsError as error:
        print(f"Output already exists: {error}", file=sys.stderr)
    except (OSError, ValueError, RuntimeError) as error:
        print(f"CopyCheck: {error}", file=sys.stderr)
    except KeyboardInterrupt:
        print("Cancelled.", file=sys.stderr)
        return 130
    return 2


if __name__ == "__main__":
    sys.exit(main())
