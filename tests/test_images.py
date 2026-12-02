"""Tests for Pillow image conversion and resizing."""

from pathlib import Path

import pytest
from PIL import Image, ImageDraw

import core


def _make_sample_image(path: Path, size: tuple[int, int], mode: str = "RGB", fmt: str = "PNG") -> None:
    img = Image.new(mode, size, (30, 120, 200, 180) if "A" in mode else (30, 120, 200))
    draw = ImageDraw.Draw(img)
    for x in range(0, size[0], 20):
        draw.line([(x, 0), (size[0] - x, size[1])], fill=(240, 80, 40), width=3)
    img.save(path, format=fmt)


def test_image_resize_dimensions_and_aspect_ratio_to_jpg(tmp_path: Path) -> None:
    src = tmp_path / "in"
    out = tmp_path / "out"
    src.mkdir()

    # 800x400 RGBA PNG -> convert to JPG with max_width=400 -> expect 400x200 JPEG.
    _make_sample_image(src / "wide.png", (800, 400), mode="RGBA", fmt="PNG")
    # 200x150 small image -> should NOT be upscaled when max_width=400.
    _make_sample_image(src / "small.png", (200, 150), mode="RGB", fmt="PNG")
    # Non-image file -> should be skipped gracefully.
    (src / "readme.txt").write_text("not an image", encoding="utf-8")

    res = core.convert_and_resize_images(
        src,
        output_folder=out,
        output_format="JPG",
        max_width=400,
        quality=85,
    )

    assert len(res.processed) == 2
    assert len(res.skipped) == 1
    assert res.skipped[0][0].name == "readme.txt"
    assert len(res.errors) == 0

    wide_out = out / "wide.jpg"
    small_out = out / "small.jpg"
    assert wide_out.exists()
    assert small_out.exists()

    with Image.open(wide_out) as im:
        assert im.format == "JPEG"
        assert im.size == (400, 200)

    with Image.open(small_out) as im:
        assert im.format == "JPEG"
        assert im.size == (200, 150)


@pytest.mark.parametrize(
    ("fmt_arg", "expected_ext", "expected_pil_fmt"),
    [
        ("PNG", ".png", "PNG"),
        ("WebP", ".webp", "WEBP"),
        ("JPG", ".jpg", "JPEG"),
    ],
)
def test_image_output_formats(
    tmp_path: Path, fmt_arg: str, expected_ext: str, expected_pil_fmt: str
) -> None:
    src = tmp_path / "src"
    out = tmp_path / f"out_{fmt_arg}"
    src.mkdir()
    _make_sample_image(src / "photo.png", (600, 300), mode="RGB", fmt="PNG")

    res = core.convert_and_resize_images(
        src,
        output_folder=out,
        output_format=fmt_arg,
        max_width=300,
        quality=80,
    )
    assert len(res.processed) == 1
    out_file = out / f"photo{expected_ext}"
    assert out_file.exists()
    with Image.open(out_file) as im:
        assert im.format == expected_pil_fmt
        assert im.size == (300, 150)


def test_image_invalid_params_raise(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        core.convert_and_resize_images(tmp_path, output_format="BMP")
    with pytest.raises(ValueError):
        core.convert_and_resize_images(tmp_path, quality=150)
    with pytest.raises(ValueError):
        core.convert_and_resize_images(tmp_path, max_width=0)
    with pytest.raises(FileNotFoundError):
        core.convert_and_resize_images(tmp_path / "missing")
