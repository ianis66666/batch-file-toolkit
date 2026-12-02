"""Tests for batch file rename preview and apply logic."""

from pathlib import Path

import pytest

import core


def test_rename_prefix_and_suffix(tmp_path: Path) -> None:
    (tmp_path / "alpha.txt").write_text("a", encoding="utf-8")
    (tmp_path / "beta.md").write_text("b", encoding="utf-8")

    preview = core.preview_rename(tmp_path, prefix="pre_", suffix="_suf")
    assert [(i.old_name, i.new_name) for i in preview] == [
        ("alpha.txt", "pre_alpha_suf.txt"),
        ("beta.md", "pre_beta_suf.md"),
    ]
    # Preview must not alter files on disk.
    assert (tmp_path / "alpha.txt").exists()
    assert not (tmp_path / "pre_alpha_suf.txt").exists()

    result = core.apply_rename(preview)
    assert len(result.renamed) == 2
    assert len(result.errors) == 0
    assert (tmp_path / "pre_alpha_suf.txt").exists()
    assert (tmp_path / "pre_beta_suf.md").exists()


def test_rename_find_and_replace(tmp_path: Path) -> None:
    (tmp_path / "invoice_draft_2026.pdf").write_bytes(b"pdf")
    (tmp_path / "notes_draft.txt").write_text("hi", encoding="utf-8")

    preview = core.preview_rename(tmp_path, find_text="draft", replace_text="final")
    result = core.apply_rename(preview)

    assert len(result.renamed) == 2
    assert (tmp_path / "invoice_final_2026.pdf").exists()
    assert (tmp_path / "notes_final.txt").exists()


def test_rename_sequential_numbering_suffix_and_prefix(tmp_path: Path) -> None:
    for name in ("b.txt", "a.txt", "c.txt"):
        (tmp_path / name).write_text(name, encoding="utf-8")

    preview_suffix = core.preview_rename(
        tmp_path,
        use_numbering=True,
        start_number=1,
        padding=3,
        number_separator="_",
        number_position="suffix",
    )
    assert [i.new_name for i in preview_suffix] == ["a_001.txt", "b_002.txt", "c_003.txt"]

    preview_prefix = core.preview_rename(
        tmp_path,
        use_numbering=True,
        start_number=10,
        padding=2,
        number_separator="-",
        number_position="prefix",
    )
    assert [i.new_name for i in preview_prefix] == ["10-a.txt", "11-b.txt", "12-c.txt"]

    res = core.apply_rename(preview_prefix)
    assert len(res.renamed) == 3
    assert sorted(p.name for p in tmp_path.iterdir()) == ["10-a.txt", "11-b.txt", "12-c.txt"]


def test_rename_conflict_detection_and_skip(tmp_path: Path) -> None:
    (tmp_path / "a_old.txt").write_text("1", encoding="utf-8")
    (tmp_path / "b_old.txt").write_text("2", encoding="utf-8")

    # Both collapse into the same name if we replace both with identical stem via find/replace.
    (tmp_path / "same_1.txt").write_text("x", encoding="utf-8")
    (tmp_path / "same_2.txt").write_text("y", encoding="utf-8")
    preview = core.preview_rename(tmp_path, find_text="same_1", replace_text="same_2")
    conflicts = [i for i in preview if i.conflict]
    assert len(conflicts) >= 1

    res = core.apply_rename(preview)
    assert len(res.errors) == 0
    # Original files remain safe because conflicting items are skipped.
    assert (tmp_path / "same_1.txt").read_text(encoding="utf-8") == "x"
    assert (tmp_path / "same_2.txt").read_text(encoding="utf-8") == "y"


def test_rename_chained_swap_safe(tmp_path: Path) -> None:
    (tmp_path / "file_1.txt").write_text("first", encoding="utf-8")
    (tmp_path / "file_2.txt").write_text("second", encoding="utf-8")

    # Shift 1->2 and 2->3 using two-phase rename without overwriting file_2.txt.
    items = [
        core.RenameItem(
            source=tmp_path / "file_1.txt",
            target=tmp_path / "file_2.txt",
            old_name="file_1.txt",
            new_name="file_2.txt",
            changed=True,
        ),
        core.RenameItem(
            source=tmp_path / "file_2.txt",
            target=tmp_path / "file_3.txt",
            old_name="file_2.txt",
            new_name="file_3.txt",
            changed=True,
        ),
    ]
    res = core.apply_rename(items)
    assert len(res.renamed) == 2
    assert len(res.errors) == 0
    assert (tmp_path / "file_2.txt").read_text(encoding="utf-8") == "first"
    assert (tmp_path / "file_3.txt").read_text(encoding="utf-8") == "second"


def test_rename_missing_folder_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        core.preview_rename(tmp_path / "does_not_exist", prefix="x_")
