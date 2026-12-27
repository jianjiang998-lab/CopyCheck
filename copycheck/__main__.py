"""Command-line interface, intentionally independent of the desktop runtime."""

import argparse
import sys
from pathlib import Path

from . import __version__
from .engine import CheckError, run
from .html_report import save_html
from .reports import check_destination, save_csv, save_manifest


def parser():
    app = argparse.ArgumentParser(prog="copycheck", description="Offline SHA-256 file verification")
    app.add_argument("--version", action="version", version=__version__)
    commands = app.add_subparsers(dest="mode", required=True)
    for mode, help_text in (
        ("compare", "Check a folder against its backup"),
        ("snapshot", "Save checksums for a folder"),
        ("verify", "Check a backup against a saved manifest"),
        ("duplicates", "Find duplicate content in one folder without deleting files"),
    ):
        cmd = commands.add_parser(mode, help=help_text)
        cmd.add_argument("origin", type=Path, metavar="MANIFEST" if mode == "verify" else "SOURCE")
        if mode in ("compare", "verify"):
            cmd.add_argument("target", type=Path, metavar="BACKUP")
        if mode != "verify":
            cmd.add_argument(
                "--ignore-system",
                action="store_true",
                help="Skip .DS_Store, Thumbs.db and desktop.ini",
            )
        if mode in ("compare", "snapshot"):
            cmd.add_argument(
                "--manifest",
                type=Path,
                required=mode == "snapshot",
                help="Write a source inventory outside the scanned folders",
            )
        if mode == "duplicates":
            cmd.add_argument(
                "--min-bytes", type=int, default=1, help="Minimum file size, in bytes (default 1)"
            )
        if mode in ("compare", "verify"):
            cmd.add_argument(
                "--review-only", action="store_true", help="Omit matches in CSV and HTML reports"
            )
        cmd.add_argument("--csv", type=Path, help="Write a new CSV report")
        cmd.add_argument("--html", type=Path, help="Write a standalone HTML report")
        cmd.add_argument("--quiet", action="store_true", help="Print only the summary")
    return app


def main():
    args = parser().parse_args()
    # A redirected Windows console may not represent every filename. Keep the
    # original Unicode paths in reports even when console output needs escapes.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    manifest = getattr(args, "manifest", None)
    try:
        outputs = [p for p in (args.csv, args.html, manifest) if p]
        if len({p.expanduser().resolve() for p in outputs}) != len(outputs):
            raise CheckError("distinct_output_paths_required")
        result = run(
            args.mode,
            args.origin,
            getattr(args, "target", None),
            ignore_system=getattr(args, "ignore_system", False),
            min_bytes=getattr(args, "min_bytes", 1),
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
                if row.group:
                    extra.append(f"group={row.group.number}  bytes={row.group.size}")
                if row.candidate:
                    extra.append(f"possible move: {row.candidate!r} ({row.candidate_count})")
                print(f"{row.status:12} {row.path!r}", " · ".join(extra))
        counts = "  ".join(f"{key}={value}" for key, value in sorted(result.counts.items()))
        skipped = result.source.skipped + (result.backup.skipped if result.backup else 0)
        if args.mode == "duplicates":
            counts = (
                f"groups={len(result.groups)}  duplicate_files={result.counts['duplicate']}  "
                f"repeated_bytes={result.repeated_bytes}  unverified={result.counts['unverified']}"
            )
        elif not result.source.files:
            print("No source files to verify.", file=sys.stderr)
        print(f"{counts or 'no files'}  skipped={skipped}  {result.elapsed:.2f}s")
        for requested in outputs:
            destination = check_destination(requested, result)
            if destination.exists():
                raise FileExistsError(str(destination))
        rows = None
        if getattr(args, "review_only", False):
            rows = [row for row in result.rows if row.status != "same"]
        # An empty or partially readable source cannot produce a manifest.
        # Check it before creating optional reports that would block a retry.
        if manifest:
            save_manifest(manifest, result)
        if args.csv:
            save_csv(args.csv, result, rows=rows)
        if args.html:
            save_html(args.html, result, rows=rows)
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
