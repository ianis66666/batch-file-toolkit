"""End-to-end CLI smoke tests for cli.py."""

from pathlib import Path

from PIL import Image

import cli


def test_cli_rename_images_duplicates_classify(tmp_path: Path) -> None:
    # 1. Rename dry-run then apply
    rdir = tmp_path / "rename"
    rdir.mkdir()
    (rdir / "item.txt").write_text("a", encoding="utf-8")
    assert cli.main(["rename", str(rdir), "--prefix", "new_", "--dry-run"]) == 0
    assert (rdir / "item.txt").exists()
    assert cli.main(["rename", str(rdir), "--prefix", "new_"]) == 0
    assert (rdir / "new_item.txt").exists()

    # 2. Images
    idir = tmp_path / "imgs"
    iout = tmp_path / "imgs_out"
    idir.mkdir()
    Image.new("RGB", (400, 200), (10, 20, 30)).save(idir / "pic.png")
    assert cli.main(["images", str(idir), "-o", str(iout), "-f", "WebP", "-w", "200", "-q", "80"]) == 0
    assert (iout / "pic.webp").exists()

    # 3. Duplicates
    ddir = tmp_path / "dups"
    dmove = tmp_path / "dups_moved"
    ddir.mkdir()
    (ddir / "a.txt").write_text("same", encoding="utf-8")
    (ddir / "b.txt").write_text("same", encoding="utf-8")
    assert cli.main(["duplicates", str(ddir), "--move-to", str(dmove)]) == 0
    assert (ddir / "a.txt").exists()
    assert not (ddir / "b.txt").exists()
    assert (dmove / "b.txt").exists()

    # 4. Classify
    cdir = tmp_path / "cls"
    cdir.mkdir()
    (cdir / "note.txt").write_text("hi", encoding="utf-8")
    (cdir / "misc.zzz").write_text("?", encoding="utf-8")
    assert cli.main(["classify", str(cdir)]) == 0
    assert (cdir / "Documents" / "note.txt").exists()
    assert (cdir / "Others" / "misc.zzz").exists()
