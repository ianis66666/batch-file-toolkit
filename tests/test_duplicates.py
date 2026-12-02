"""Tests for SHA-256 duplicate file detection and moving."""

from pathlib import Path

import pytest

import core


def test_duplicate_detection_same_vs_different_content(tmp_path: Path) -> None:
    sub = tmp_path / "nested"
    sub.mkdir()

    # Identical content across different filenames and folders.
    f1 = tmp_path / "a_original.txt"
    f2 = sub / "z_duplicate.txt"
    f1.write_bytes(b"identical payload 123456")
    f2.write_bytes(b"identical payload 123456")

    # Different content with the exact same byte length (ensures SHA-256 distinguishes them).
    f3 = tmp_path / "different_same_size.txt"
    f3.write_bytes(b"different payload 999999")
    assert f1.stat().st_size == f3.stat().st_size

    # Different content and size.
    f4 = tmp_path / "unique.txt"
    f4.write_bytes(b"short")

    scan = core.find_duplicates(tmp_path, recursive=True)
    assert scan.scanned_files == 4
    assert len(scan.errors) == 0
    assert len(scan.groups) == 1

    group = scan.groups[0]
    assert set(group.files) == {f1.resolve(), f2.resolve()}
    assert group.keep == f1.resolve()
    assert group.duplicates == [f2.resolve()]


def test_move_duplicates_keeps_first_and_handles_collisions(tmp_path: Path) -> None:
    src = tmp_path / "src"
    sub1 = src / "sub1"
    sub2 = src / "sub2"
    sub1.mkdir(parents=True)
    sub2.mkdir(parents=True)
    dest = tmp_path / "duplicates_out"

    # Three identical files, two sharing the same basename in different subfolders.
    keep_file = src / "report.txt"
    dup_a = sub1 / "report.txt"
    dup_b = sub2 / "report.txt"
    for p in (keep_file, dup_a, dup_b):
        p.write_text("exact duplicate content", encoding="utf-8")

    scan = core.find_duplicates(src, recursive=True)
    assert len(scan.groups) == 1

    move_res = core.move_duplicates(scan.groups, dest)
    assert len(move_res.moved) == 2
    assert len(move_res.errors) == 0

    # First file remains untouched.
    assert keep_file.exists()
    assert not dup_a.exists()
    assert not dup_b.exists()

    # Both duplicates arrived safely in destination without overwriting each other.
    moved_names = sorted(p.name for p in dest.iterdir())
    assert moved_names == ["report.txt", "report_1.txt"]


def test_duplicates_missing_folder_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        core.find_duplicates(tmp_path / "nonexistent")
