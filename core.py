"""Core offline file-processing engine for Batch File Toolkit.

Provides four self-contained features imported by both the tkinter GUI (app.py)
and the argparse CLI (cli.py):
1. Batch file rename (prefix, suffix, find/replace, sequential numbering, preview).
2. Image conversion and resizing via Pillow (JPG/PNG/WebP, max width, quality).
3. Duplicate file detection (SHA-256) and moving duplicates while keeping the first.
4. Auto-classification into subfolders by extension using an editable JSON mapping.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Sequence

from PIL import Image, ImageOps, UnidentifiedImageError

# ---------------------------------------------------------------------------
# Constants & defaults
# ---------------------------------------------------------------------------

SUPPORTED_IMAGE_FORMATS: dict[str, tuple[str, str]] = {
    "JPG": ("JPEG", ".jpg"),
    "JPEG": ("JPEG", ".jpg"),
    "PNG": ("PNG", ".png"),
    "WEBP": ("WEBP", ".webp"),
}

DEFAULT_OTHER_CATEGORY = "Others"

DEFAULT_CLASSIFY_MAPPING: dict[str, list[str]] = {
    "Documents": [
        ".pdf", ".doc", ".docx", ".txt", ".rtf", ".odt", ".md",
        ".xls", ".xlsx", ".csv", ".ppt", ".pptx", ".epub",
    ],
    "Images": [
        ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp",
        ".tiff", ".tif", ".svg", ".ico", ".heic",
    ],
    "Videos": [
        ".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v",
    ],
    "Audio": [
        ".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".wma", ".opus",
    ],
    "Archives": [
        ".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".tgz",
    ],
}


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def get_default_config_path() -> Path:
    """Locate classify_config.json next to the script or bundled PyInstaller executable."""
    candidates: list[Path] = []
    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).resolve().parent / "classify_config.json")
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "classify_config.json")
    candidates.append(Path(__file__).resolve().parent / "classify_config.json")

    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return candidates[0]


def validate_directory(folder: str | Path) -> Path:
    """Validate that *folder* exists and is an accessible directory."""
    path = Path(folder).expanduser()
    if not path.exists():
        raise FileNotFoundError(f"Folder not found: {path}")
    if not path.is_dir():
        raise NotADirectoryError(f"Path is not a folder: {path}")
    # Trigger a quick permission check early.
    try:
        next(os.scandir(path), None)
    except PermissionError as exc:
        raise PermissionError(f"Permission denied accessing folder: {path}") from exc
    return path.resolve()


def _is_relative_to(path: Path, parent: Path) -> bool:
    """Return True if *path* is equal to or inside *parent*."""
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _unique_destination(dest: Path) -> Path:
    """Return *dest* if unused, otherwise append _1, _2, ... before the extension."""
    if not dest.exists():
        return dest
    stem = dest.stem
    suffix = dest.suffix
    parent = dest.parent
    counter = 1
    while True:
        candidate = parent / f"{stem}_{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def _iter_files(
    folder: Path,
    *,
    recursive: bool = False,
    exclude_dirs: Sequence[Path] = (),
) -> tuple[list[Path], list[tuple[Path, str]]]:
    """Collect regular files inside *folder* deterministically while catching OS errors."""
    resolved_excludes = [p.resolve() for p in exclude_dirs]
    files: list[Path] = []
    errors: list[tuple[Path, str]] = []

    def _is_excluded(dir_path: Path) -> bool:
        resolved = dir_path.resolve()
        return any(
            resolved == ex or _is_relative_to(resolved, ex)
            for ex in resolved_excludes
        )

    if not recursive:
        try:
            with os.scandir(folder) as it:
                for entry in it:
                    entry_path = Path(entry.path)
                    try:
                        if entry.is_file(follow_symlinks=False):
                            files.append(entry_path)
                    except OSError as exc:
                        errors.append((entry_path, str(exc)))
        except OSError as exc:
            errors.append((folder, str(exc)))
    else:
        def _onerror(exc: OSError) -> None:
            err_path = Path(exc.filename) if exc.filename else folder
            errors.append((err_path, str(exc)))

        for root, dirnames, filenames in os.walk(folder, onerror=_onerror):
            root_path = Path(root)
            # Prune excluded subdirectories in-place so os.walk skips them.
            dirnames[:] = sorted(
                d for d in dirnames if not _is_excluded(root_path / d)
            )
            for name in sorted(filenames):
                file_path = root_path / name
                try:
                    if file_path.is_file() and not file_path.is_symlink():
                        files.append(file_path)
                except OSError as exc:
                    errors.append((file_path, str(exc)))

    files.sort(key=lambda p: str(p).lower())
    return files, errors


# ---------------------------------------------------------------------------
# Feature 1: Batch File Rename
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RenameItem:
    """Preview entry for a single file rename operation."""
    source: Path
    target: Path
    old_name: str
    new_name: str
    changed: bool
    conflict: str | None = None


@dataclass
class RenameResult:
    """Summary of an applied batch rename operation."""
    renamed: list[tuple[Path, Path]] = field(default_factory=list)
    skipped: list[tuple[Path, str]] = field(default_factory=list)
    errors: list[tuple[Path, str]] = field(default_factory=list)


def preview_rename(
    folder: str | Path,
    *,
    prefix: str = "",
    suffix: str = "",
    find_text: str = "",
    replace_text: str = "",
    use_numbering: bool = False,
    start_number: int = 1,
    padding: int = 3,
    number_separator: str = "_",
    number_position: str = "suffix",
    recursive: bool = False,
    include_extension_in_replace: bool = False,
) -> list[RenameItem]:
    """Build a rename preview list without touching the filesystem.

    Transformations are applied in this order:
    1. Find & replace (on stem by default, or full filename if requested)
    2. Prefix and suffix added to the filename stem
    3. Optional sequential numbering (at suffix or prefix of the stem)
    """
    if padding < 1:
        raise ValueError("Number padding must be at least 1.")
    if number_position not in ("prefix", "suffix"):
        raise ValueError("number_position must be 'prefix' or 'suffix'.")

    base_dir = validate_directory(folder)
    files, _ = _iter_files(base_dir, recursive=recursive)

    provisional: list[tuple[Path, Path, str, str, str | None]] = []
    current_num = start_number

    for file_path in files:
        old_name = file_path.name
        stem = file_path.stem
        ext = file_path.suffix

        if find_text:
            if include_extension_in_replace:
                replaced_full = old_name.replace(find_text, replace_text)
                replaced_path = Path(replaced_full)
                stem = replaced_path.stem
                ext = replaced_path.suffix
            else:
                stem = stem.replace(find_text, replace_text)

        new_stem = f"{prefix}{stem}{suffix}"

        if use_numbering:
            num_str = f"{current_num:0{padding}d}"
            if number_position == "prefix":
                new_stem = f"{num_str}{number_separator}{new_stem}" if new_stem else num_str
            else:
                new_stem = f"{new_stem}{number_separator}{num_str}" if new_stem else num_str
            current_num += 1

        new_name = f"{new_stem}{ext}"
        conflict: str | None = None

        if not new_name or new_name in (".", "..") or "/" in new_name or "\\" in new_name:
            conflict = "Invalid target filename"

        target_path = file_path.parent / new_name
        provisional.append((file_path, target_path, old_name, new_name, conflict))

    # Detect collisions within the batch and against untouched existing files.
    source_keys = {str(src).lower() for src, *_ in provisional}
    target_counts: dict[str, int] = {}
    for _, tgt, _, _, conflict in provisional:
        if conflict is None:
            key = str(tgt).lower()
            target_counts[key] = target_counts.get(key, 0) + 1

    items: list[RenameItem] = []
    for src, tgt, old_name, new_name, conflict in provisional:
        changed = old_name != new_name
        target_key = str(tgt).lower()
        source_key = str(src).lower()

        if conflict is None and changed:
            if target_counts.get(target_key, 0) > 1:
                conflict = "Duplicate target filename in batch"
            elif target_key != source_key and tgt.exists() and target_key not in source_keys:
                conflict = "Target file already exists"

        items.append(
            RenameItem(
                source=src,
                target=tgt,
                old_name=old_name,
                new_name=new_name,
                changed=changed,
                conflict=conflict,
            )
        )
    return items


def apply_rename(items: Sequence[RenameItem]) -> RenameResult:
    """Apply a list of previewed RenameItems safely, using two-phase renaming for chains."""
    result = RenameResult()
    actionable: list[RenameItem] = []

    for item in items:
        if item.conflict:
            result.skipped.append((item.source, item.conflict))
        elif not item.changed:
            result.skipped.append((item.source, "Unchanged"))
        else:
            actionable.append(item)

    if not actionable:
        return result

    # Identify items whose target collides with another actionable item's source
    # (e.g. file_1 -> file_2, file_2 -> file_3) or case-only renames on Windows.
    actionable_source_keys = {str(it.source).lower() for it in actionable}
    staged: list[tuple[RenameItem, Path]] = []
    direct: list[RenameItem] = []

    for item in actionable:
        target_key = str(item.target).lower()
        if target_key in actionable_source_keys:
            staged.append((item, item.source))
        else:
            direct.append(item)

    # Phase 1: move conflicting sources to temporary names in their own folder.
    temp_moves: list[tuple[RenameItem, Path]] = []
    for item, src in staged:
        tmp_path = src.parent / f".bft_tmp_{uuid.uuid4().hex}_{src.name}"
        try:
            src.rename(tmp_path)
            temp_moves.append((item, tmp_path))
        except OSError as exc:
            result.errors.append((src, str(exc)))

    # Phase 2a: perform direct renames.
    for item in direct:
        try:
            item.source.rename(item.target)
            result.renamed.append((item.source, item.target))
        except OSError as exc:
            result.errors.append((item.source, str(exc)))

    # Phase 2b: move staged temp files to their final destinations.
    for item, tmp_path in temp_moves:
        try:
            tmp_path.rename(item.target)
            result.renamed.append((item.source, item.target))
        except OSError as exc:
            # Attempt to restore original filename on failure.
            try:
                tmp_path.rename(item.source)
            except OSError:
                pass
            result.errors.append((item.source, str(exc)))

    return result


# ---------------------------------------------------------------------------
# Feature 2: Image Convert / Resize (Pillow)
# ---------------------------------------------------------------------------

@dataclass
class ImageProcessResult:
    """Summary of batch image conversion and resizing."""
    processed: list[tuple[Path, Path, tuple[int, int]]] = field(default_factory=list)
    skipped: list[tuple[Path, str]] = field(default_factory=list)
    errors: list[tuple[Path, str]] = field(default_factory=list)


def _prepare_image_for_jpeg(img: Image.Image) -> Image.Image:
    """Convert any Pillow image mode safely to RGB for JPEG output."""
    if img.mode == "RGB":
        return img
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.split()[3])
        return background
    return img.convert("RGB")


def convert_and_resize_images(
    source_folder: str | Path,
    output_folder: str | Path | None = None,
    *,
    output_format: str = "JPG",
    max_width: int | None = None,
    quality: int = 85,
    recursive: bool = False,
    overwrite: bool = False,
) -> ImageProcessResult:
    """Convert images in *source_folder* to JPG/PNG/WebP and optionally resize by max width.

    Non-image files are skipped gracefully without failing the batch.
    Aspect ratio is always preserved; images narrower than *max_width* are not upscaled.
    """
    fmt_key = output_format.strip().upper()
    if fmt_key not in SUPPORTED_IMAGE_FORMATS:
        raise ValueError(
            f"Unsupported output format '{output_format}'. Choose from JPG, PNG, or WebP."
        )
    if max_width is not None and max_width <= 0:
        raise ValueError("max_width must be a positive integer.")
    if not (1 <= quality <= 100):
        raise ValueError("quality must be between 1 and 100.")

    src_dir = validate_directory(source_folder)
    out_dir = Path(output_folder).expanduser().resolve() if output_folder else (src_dir / "converted")

    try:
        out_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise PermissionError(f"Cannot create output folder '{out_dir}': {exc}") from exc

    pillow_format, target_ext = SUPPORTED_IMAGE_FORMATS[fmt_key]
    excludes = [out_dir] if out_dir != src_dir and _is_relative_to(out_dir, src_dir) else []
    files, scan_errors = _iter_files(src_dir, recursive=recursive, exclude_dirs=excludes)

    result = ImageProcessResult(errors=list(scan_errors))

    for file_path in files:
        try:
            with Image.open(file_path) as raw_img:
                img = ImageOps.exif_transpose(raw_img)

                if max_width is not None and img.width > max_width:
                    new_height = max(1, round(img.height * (max_width / img.width)))
                    img = img.resize((max_width, new_height), Image.Resampling.LANCZOS)

                final_size = img.size

                if recursive:
                    rel_parent = file_path.parent.relative_to(src_dir)
                    dest_dir = out_dir / rel_parent
                    dest_dir.mkdir(parents=True, exist_ok=True)
                else:
                    dest_dir = out_dir

                dest_path = dest_dir / f"{file_path.stem}{target_ext}"
                if not overwrite:
                    dest_path = _unique_destination(dest_path)

                save_kwargs: dict[str, object] = {}
                if pillow_format == "JPEG":
                    img_to_save = _prepare_image_for_jpeg(img)
                    save_kwargs = {"quality": quality, "optimize": True}
                elif pillow_format == "WEBP":
                    img_to_save = img if img.mode in ("RGB", "RGBA") else img.convert("RGBA")
                    save_kwargs = {"quality": quality}
                else:  # PNG
                    img_to_save = img
                    # Map quality (1..100) inversely to PNG compress_level (9..0) gently,
                    # while keeping optimize=True.
                    compress_level = max(0, min(9, round((100 - quality) * 9 / 100)))
                    save_kwargs = {"optimize": True, "compress_level": compress_level}

                img_to_save.save(dest_path, format=pillow_format, **save_kwargs)
                result.processed.append((file_path, dest_path, final_size))

        except UnidentifiedImageError:
            result.skipped.append((file_path, "Not an image file"))
        except (PermissionError, OSError) as exc:
            result.errors.append((file_path, str(exc)))

    return result


# ---------------------------------------------------------------------------
# Feature 3: Duplicate File Finder (SHA-256)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DuplicateGroup:
    """A set of two or more files sharing the same SHA-256 hash."""
    sha256: str
    size_bytes: int
    files: list[Path]

    @property
    def keep(self) -> Path:
        return self.files[0]

    @property
    def duplicates(self) -> list[Path]:
        return self.files[1:]


@dataclass
class DuplicateScanResult:
    """Result of scanning a directory for duplicate files."""
    groups: list[DuplicateGroup] = field(default_factory=list)
    scanned_files: int = 0
    errors: list[tuple[Path, str]] = field(default_factory=list)


@dataclass
class DuplicateMoveResult:
    """Summary of moving duplicate files into a quarantine/destination folder."""
    moved: list[tuple[Path, Path]] = field(default_factory=list)
    skipped: list[tuple[Path, str]] = field(default_factory=list)
    errors: list[tuple[Path, str]] = field(default_factory=list)


def compute_sha256(file_path: Path, chunk_size: int = 65536) -> str:
    """Compute the SHA-256 hex digest of a file incrementally."""
    hasher = hashlib.sha256()
    with open(file_path, "rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def find_duplicates(
    folder: str | Path,
    *,
    recursive: bool = True,
    exclude_folders: Sequence[str | Path] = (),
) -> DuplicateScanResult:
    """Find duplicate files in *folder* using file size pre-grouping and SHA-256."""
    src_dir = validate_directory(folder)
    excludes = [Path(p).expanduser().resolve() for p in exclude_folders]
    files, errors = _iter_files(src_dir, recursive=recursive, exclude_dirs=excludes)

    size_buckets: dict[int, list[Path]] = {}
    for file_path in files:
        try:
            size = file_path.stat().st_size
            size_buckets.setdefault(size, []).append(file_path)
        except OSError as exc:
            errors.append((file_path, str(exc)))

    hash_buckets: dict[tuple[int, str], list[Path]] = {}
    for size, candidates in size_buckets.items():
        if len(candidates) < 2:
            continue
        for file_path in candidates:
            try:
                digest = compute_sha256(file_path)
                hash_buckets.setdefault((size, digest), []).append(file_path)
            except OSError as exc:
                errors.append((file_path, str(exc)))

    groups: list[DuplicateGroup] = []
    for (size, digest), matched_files in hash_buckets.items():
        if len(matched_files) > 1:
            sorted_files = sorted(matched_files, key=lambda p: str(p).lower())
            groups.append(DuplicateGroup(sha256=digest, size_bytes=size, files=sorted_files))

    groups.sort(key=lambda g: str(g.keep).lower())
    return DuplicateScanResult(groups=groups, scanned_files=len(files), errors=errors)


def move_duplicates(
    groups: Sequence[DuplicateGroup],
    destination_folder: str | Path,
) -> DuplicateMoveResult:
    """Move all duplicate files (keeping the first in each group) to *destination_folder*."""
    dest_dir = Path(destination_folder).expanduser().resolve()
    try:
        dest_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise PermissionError(f"Cannot create destination folder '{dest_dir}': {exc}") from exc

    result = DuplicateMoveResult()

    for group in groups:
        for dup_path in group.duplicates:
            if not dup_path.exists():
                result.skipped.append((dup_path, "File no longer exists"))
                continue
            if _is_relative_to(dup_path, dest_dir):
                result.skipped.append((dup_path, "Already in destination folder"))
                continue
            target = _unique_destination(dest_dir / dup_path.name)
            try:
                shutil.move(str(dup_path), str(target))
                result.moved.append((dup_path, target))
            except OSError as exc:
                result.errors.append((dup_path, str(exc)))

    return result


# ---------------------------------------------------------------------------
# Feature 4: Auto-Classify by Extension
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ClassifyItem:
    """Preview entry for classifying a single file into a category folder."""
    source: Path
    category: str
    target: Path


@dataclass
class ClassifyResult:
    """Summary of auto-classification."""
    moved: list[tuple[Path, Path, str]] = field(default_factory=list)
    skipped: list[tuple[Path, str]] = field(default_factory=list)
    errors: list[tuple[Path, str]] = field(default_factory=list)


def normalize_classify_mapping(mapping: Mapping[str, Sequence[str]]) -> dict[str, list[str]]:
    """Normalize category -> extensions mapping (lowercase, leading dot, deduplicated)."""
    normalized: dict[str, list[str]] = {}
    for category, extensions in mapping.items():
        clean_cat = str(category).strip()
        if not clean_cat:
            continue
        clean_exts: list[str] = []
        seen: set[str] = set()
        for ext in extensions:
            raw = str(ext).strip().lower()
            if not raw:
                continue
            if not raw.startswith("."):
                raw = f".{raw}"
            if raw not in seen:
                seen.add(raw)
                clean_exts.append(raw)
        normalized[clean_cat] = clean_exts
    return normalized


def load_classify_mapping(config_path: str | Path | None = None) -> dict[str, list[str]]:
    """Load an extension-to-folder mapping from JSON, or return the default mapping."""
    if config_path is None:
        return normalize_classify_mapping(DEFAULT_CLASSIFY_MAPPING)

    path = Path(config_path).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"Classification config file not found: {path}")

    try:
        raw_data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in config file '{path}': {exc}") from exc

    if not isinstance(raw_data, dict):
        raise ValueError("Classification config must be a JSON object mapping folder names to extension lists.")

    for key, val in raw_data.items():
        if not isinstance(val, list):
            raise ValueError(f"Extensions for category '{key}' must be a JSON list.")

    return normalize_classify_mapping(raw_data)


def save_classify_mapping(
    mapping: Mapping[str, Sequence[str]],
    config_path: str | Path,
) -> Path:
    """Write a normalized classification mapping to a JSON file."""
    path = Path(config_path).expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    normalized = normalize_classify_mapping(mapping)
    path.write_text(json.dumps(normalized, indent=2) + "\n", encoding="utf-8")
    return path


def get_category_for_extension(
    extension: str,
    mapping: Mapping[str, Sequence[str]] | None = None,
    other_category: str = DEFAULT_OTHER_CATEGORY,
) -> str:
    """Return the target subfolder name for *extension*, falling back to *other_category*."""
    active_mapping = (
        normalize_classify_mapping(mapping)
        if mapping is not None
        else DEFAULT_CLASSIFY_MAPPING
    )
    ext = extension.strip().lower()
    if ext and not ext.startswith("."):
        ext = f".{ext}"

    for category, extensions in active_mapping.items():
        if ext in extensions:
            return category
    return other_category


def preview_classify(
    folder: str | Path,
    mapping: Mapping[str, Sequence[str]] | None = None,
    *,
    config_path: str | Path | None = None,
    other_category: str = DEFAULT_OTHER_CATEGORY,
) -> list[ClassifyItem]:
    """Preview how top-level files in *folder* would be classified."""
    base_dir = validate_directory(folder)
    if mapping is not None:
        active_mapping = normalize_classify_mapping(mapping)
    elif config_path is not None:
        active_mapping = load_classify_mapping(config_path)
    else:
        active_mapping = normalize_classify_mapping(DEFAULT_CLASSIFY_MAPPING)

    files, _ = _iter_files(base_dir, recursive=False)
    items: list[ClassifyItem] = []
    for file_path in files:
        category = get_category_for_extension(
            file_path.suffix,
            mapping=active_mapping,
            other_category=other_category,
        )
        target = base_dir / category / file_path.name
        items.append(ClassifyItem(source=file_path, category=category, target=target))
    return items


def classify_files(
    folder: str | Path,
    mapping: Mapping[str, Sequence[str]] | None = None,
    *,
    config_path: str | Path | None = None,
    other_category: str = DEFAULT_OTHER_CATEGORY,
    dry_run: bool = False,
) -> ClassifyResult:
    """Move top-level files in *folder* into category subfolders based on extension."""
    items = preview_classify(
        folder,
        mapping=mapping,
        config_path=config_path,
        other_category=other_category,
    )
    result = ClassifyResult()

    for item in items:
        if dry_run:
            result.moved.append((item.source, item.target, item.category))
            continue

        try:
            item.target.parent.mkdir(parents=True, exist_ok=True)
            final_target = _unique_destination(item.target)
            shutil.move(str(item.source), str(final_target))
            result.moved.append((item.source, final_target, item.category))
        except OSError as exc:
            result.errors.append((item.source, str(exc)))

    return result
