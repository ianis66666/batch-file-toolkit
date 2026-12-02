"""Tests for auto-classify extension mapping and file sorting."""

import json
from pathlib import Path

import pytest

import core


def test_default_mapping_known_and_unknown_extensions() -> None:
    assert core.get_category_for_extension(".pdf") == "Documents"
    assert core.get_category_for_extension(".JPG") == "Images"
    assert core.get_category_for_extension("mp4") == "Videos"
    assert core.get_category_for_extension(".mp3") == "Audio"
    assert core.get_category_for_extension(".zip") == "Archives"
    # Unknown extension goes to Others.
    assert core.get_category_for_extension(".xyz123") == "Others"
    assert core.get_category_for_extension("") == "Others"


def test_custom_mapping_respected_via_dict_and_json(tmp_path: Path) -> None:
    custom = {
        "Scripts": [".py", "ps1"],
        "Spreadsheets": [".csv", ".xlsx"],
    }
    cfg_file = tmp_path / "custom_map.json"
    core.save_classify_mapping(custom, cfg_file)

    loaded = core.load_classify_mapping(cfg_file)
    assert loaded == {"Scripts": [".py", ".ps1"], "Spreadsheets": [".csv", ".xlsx"]}

    target_dir = tmp_path / "messy"
    target_dir.mkdir()
    (target_dir / "tool.py").write_text("print(1)", encoding="utf-8")
    (target_dir / "data.CSV").write_text("a,b", encoding="utf-8")
    (target_dir / "mystery.unknown").write_text("?", encoding="utf-8")

    # Dry run leaves files in place.
    dry = core.classify_files(target_dir, config_path=cfg_file, dry_run=True)
    assert len(dry.moved) == 3
    assert (target_dir / "tool.py").exists()

    # Actual run moves files into custom categories + Others.
    res = core.classify_files(target_dir, config_path=cfg_file)
    assert len(res.moved) == 3
    assert len(res.errors) == 0
    assert (target_dir / "Scripts" / "tool.py").exists()
    assert (target_dir / "Spreadsheets" / "data.CSV").exists()
    assert (target_dir / "Others" / "mystery.unknown").exists()


def test_classify_default_config_and_ignores_subfolders(tmp_path: Path) -> None:
    (tmp_path / "doc.txt").write_text("hello", encoding="utf-8")
    (tmp_path / "pic.png").write_bytes(b"fake")
    (tmp_path / "weird.qzx").write_bytes(b"data")
    existing_sub = tmp_path / "KeepMe"
    existing_sub.mkdir()
    (existing_sub / "inside.txt").write_text("stay", encoding="utf-8")

    res = core.classify_files(tmp_path)
    assert len(res.moved) == 3
    assert (tmp_path / "Documents" / "doc.txt").exists()
    assert (tmp_path / "Images" / "pic.png").exists()
    assert (tmp_path / "Others" / "weird.qzx").exists()
    # Existing subfolder and its contents were not disturbed.
    assert (existing_sub / "inside.txt").exists()


def test_invalid_json_config_raises(tmp_path: Path) -> None:
    bad_cfg = tmp_path / "bad.json"
    bad_cfg.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ValueError):
        core.load_classify_mapping(bad_cfg)

    wrong_shape = tmp_path / "list.json"
    wrong_shape.write_text(json.dumps(["a", "b"]), encoding="utf-8")
    with pytest.raises(ValueError):
        core.load_classify_mapping(wrong_shape)
