"""Command-line interface for Batch File Toolkit.

Exposes all four offline operations from core.py:
  - rename      Batch rename files (prefix, suffix, find/replace, numbering)
  - images      Convert & resize images with Pillow (JPG, PNG, WebP)
  - duplicates  Find duplicate files via SHA-256 and optionally move them
  - classify    Auto-sort files into extension-based subfolders
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

import core


def _format_size(num_bytes: int) -> str:
    """Format byte size into a readable string."""
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024
    return f"{num_bytes} B"


def _cmd_rename(args: argparse.Namespace) -> int:
    items = core.preview_rename(
        args.folder,
        prefix=args.prefix,
        suffix=args.suffix,
        find_text=args.find,
        replace_text=args.replace,
        use_numbering=args.number,
        start_number=args.start,
        padding=args.padding,
        number_separator=args.separator,
        number_position=args.number_position,
        recursive=args.recursive,
    )

    if not items:
        print("No files found to rename.")
        return 0

    header = "PREVIEW (dry run)" if args.dry_run else "RENAME PLAN"
    print(f"=== {header} ({len(items)} file(s)) ===")
    for item in items:
        if item.conflict:
            status = f"[CONFLICT: {item.conflict}]"
        elif not item.changed:
            status = "[unchanged]"
        else:
            status = "->"
        print(f"  {item.old_name}  {status}  {item.new_name}")

    if args.dry_run:
        changed_count = sum(1 for i in items if i.changed and not i.conflict)
        conflict_count = sum(1 for i in items if i.conflict)
        print(f"\nDry run complete: {changed_count} ready to rename, {conflict_count} conflict(s).")
        return 0

    result = core.apply_rename(items)
    print(
        f"\nDone: {len(result.renamed)} renamed, "
        f"{len(result.skipped)} skipped, {len(result.errors)} error(s)."
    )
    for path, err in result.errors:
        print(f"  ERROR {path}: {err}", file=sys.stderr)
    return 1 if result.errors else 0


def _cmd_images(args: argparse.Namespace) -> int:
    result = core.convert_and_resize_images(
        args.folder,
        output_folder=args.output,
        output_format=args.format,
        max_width=args.max_width,
        quality=args.quality,
        recursive=args.recursive,
        overwrite=args.overwrite,
    )

    for src, dst, (w, h) in result.processed:
        print(f"  OK    {src.name} -> {dst} ({w}x{h})")
    for src, reason in result.skipped:
        print(f"  SKIP  {src.name} ({reason})")
    for src, err in result.errors:
        print(f"  ERROR {src}: {err}", file=sys.stderr)

    print(
        f"\nDone: {len(result.processed)} converted, "
        f"{len(result.skipped)} skipped, {len(result.errors)} error(s)."
    )
    return 1 if result.errors else 0


def _cmd_duplicates(args: argparse.Namespace) -> int:
    excludes = [args.move_to] if args.move_to else []
    scan = core.find_duplicates(
        args.folder,
        recursive=not args.no_recursive,
        exclude_folders=excludes,
    )

    print(f"Scanned {scan.scanned_files} file(s). Found {len(scan.groups)} duplicate group(s).")
    for idx, group in enumerate(scan.groups, start=1):
        print(
            f"\nGroup {idx} ({_format_size(group.size_bytes)}, "
            f"SHA-256: {group.sha256[:12]}...):"
        )
        print(f"  [KEEP] {group.keep}")
        for dup in group.duplicates:
            print(f"  [DUP ] {dup}")

    for path, err in scan.errors:
        print(f"  ERROR {path}: {err}", file=sys.stderr)

    if args.move_to and scan.groups:
        move_res = core.move_duplicates(scan.groups, args.move_to)
        print(
            f"\nMoved {len(move_res.moved)} duplicate file(s) to '{Path(args.move_to).resolve()}', "
            f"{len(move_res.skipped)} skipped, {len(move_res.errors)} error(s)."
        )
        for src, dst in move_res.moved:
            print(f"  MOVED {src} -> {dst}")
        for path, err in move_res.errors:
            print(f"  ERROR {path}: {err}", file=sys.stderr)
        return 1 if (scan.errors or move_res.errors) else 0

    return 1 if scan.errors else 0


def _cmd_classify(args: argparse.Namespace) -> int:
    config_path: Path | None = None
    if args.config:
        config_path = Path(args.config)
    else:
        default_cfg = core.get_default_config_path()
        if default_cfg.is_file():
            config_path = default_cfg

    result = core.classify_files(
        args.folder,
        config_path=config_path,
        dry_run=args.dry_run,
    )

    prefix = "[PREVIEW] " if args.dry_run else ""
    for src, dst, category in result.moved:
        print(f"  {prefix}{src.name} -> {category}/{dst.name}")
    for src, err in result.errors:
        print(f"  ERROR {src}: {err}", file=sys.stderr)

    action_word = "would be moved" if args.dry_run else "moved"
    print(f"\nDone: {len(result.moved)} file(s) {action_word}, {len(result.errors)} error(s).")
    return 1 if result.errors else 0


def build_parser() -> argparse.ArgumentParser:
    """Create the top-level CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="batch-file-toolkit",
        description="Batch File Toolkit — offline batch rename, image conversion, duplicate finder, and auto-classify.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # 1. rename
    p_rename = subparsers.add_parser(
        "rename",
        help="Batch rename files with prefix, suffix, find/replace, and sequential numbering.",
    )
    p_rename.add_argument("folder", help="Folder containing files to rename.")
    p_rename.add_argument("--prefix", default="", help="Text to prepend to filenames.")
    p_rename.add_argument("--suffix", default="", help="Text to append before the extension.")
    p_rename.add_argument("--find", default="", help="Substring to find in filename stems.")
    p_rename.add_argument("--replace", default="", help="Replacement text for --find.")
    p_rename.add_argument(
        "--number",
        action="store_true",
        help="Add sequential numbers to filenames.",
    )
    p_rename.add_argument("--start", type=int, default=1, help="Starting number (default: 1).")
    p_rename.add_argument("--padding", type=int, default=3, help="Zero-padding digits (default: 3).")
    p_rename.add_argument("--separator", default="_", help="Separator before/after number (default: '_').")
    p_rename.add_argument(
        "--number-position",
        choices=("prefix", "suffix"),
        default="suffix",
        help="Place sequential number at 'prefix' or 'suffix' (default: suffix).",
    )
    p_rename.add_argument("--recursive", action="store_true", help="Include files in subfolders.")
    p_rename.add_argument(
        "--dry-run",
        "--preview",
        dest="dry_run",
        action="store_true",
        help="Show rename preview without modifying files.",
    )
    p_rename.set_defaults(func=_cmd_rename)

    # 2. images
    p_images = subparsers.add_parser(
        "images",
        help="Batch convert and resize images (JPG, PNG, WebP).",
    )
    p_images.add_argument("folder", help="Source folder containing images.")
    p_images.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output folder (default: <folder>/converted).",
    )
    p_images.add_argument(
        "-f",
        "--format",
        default="JPG",
        choices=("JPG", "JPEG", "PNG", "WEBP", "jpg", "jpeg", "png", "webp", "WebP"),
        help="Target image format (default: JPG).",
    )
    p_images.add_argument(
        "-w",
        "--max-width",
        type=int,
        default=None,
        help="Maximum width in pixels (keeps aspect ratio; omits upscaling).",
    )
    p_images.add_argument(
        "-q",
        "--quality",
        type=int,
        default=85,
        help="Output quality 1-100 (default: 85).",
    )
    p_images.add_argument("--recursive", action="store_true", help="Include images in subfolders.")
    p_images.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite existing files in the output folder instead of renaming.",
    )
    p_images.set_defaults(func=_cmd_images)

    # 3. duplicates
    p_dup = subparsers.add_parser(
        "duplicates",
        help="Find duplicate files by SHA-256 hash and optionally move duplicates.",
    )
    p_dup.add_argument("folder", help="Folder to scan for duplicate files.")
    p_dup.add_argument(
        "--no-recursive",
        action="store_true",
        help="Only scan top-level files (do not recurse into subfolders).",
    )
    p_dup.add_argument(
        "--move-to",
        default=None,
        help="Destination folder to move duplicate files into (keeps first file in each group).",
    )
    p_dup.set_defaults(func=_cmd_duplicates)

    # 4. classify
    p_cls = subparsers.add_parser(
        "classify",
        help="Auto-classify files into subfolders by extension using a JSON mapping.",
    )
    p_cls.add_argument("folder", help="Folder whose files should be organized.")
    p_cls.add_argument(
        "-c",
        "--config",
        default=None,
        help="Path to a custom JSON extension-mapping config file.",
    )
    p_cls.add_argument(
        "--dry-run",
        "--preview",
        dest="dry_run",
        action="store_true",
        help="Preview classification without moving files.",
    )
    p_cls.set_defaults(func=_cmd_classify)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for CLI execution."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (FileNotFoundError, NotADirectoryError, PermissionError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
