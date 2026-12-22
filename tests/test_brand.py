"""Tests for packaged brand assets."""

from __future__ import annotations

from pathlib import Path

from PIL import Image


def test_brand_assets() -> None:
    """All brand assets exist with the expected dimensions."""
    brand = (
        Path(__file__).resolve().parents[1] / "custom_components" / "incus" / "brand"
    )
    expected = {
        "icon.png": (256, 256),
        "icon@2x.png": (512, 512),
        "logo.png": (277, 256),
        "logo@2x.png": (555, 512),
        "dark_icon.png": (256, 256),
        "dark_icon@2x.png": (512, 512),
        "dark_logo.png": (277, 256),
        "dark_logo@2x.png": (555, 512),
    }
    for name, size in expected.items():
        image = Image.open(brand / name)
        assert image.size == size, name
        assert image.mode == "RGBA", name
