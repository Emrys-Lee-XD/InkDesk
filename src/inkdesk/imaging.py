"""Image processing, EXIF orientation, grayscale profiles, and frame validation."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

CANVAS_WIDTH = 600
CANVAS_HEIGHT = 800
VALID_GRAY_PROFILES = ("original_gray", "contrast", "dither")


class RenderError(RuntimeError):
    """Raised when a rendered frame violates size, mode, or visual invariants."""


def prepare_artwork(
    path: Path | str,
    target_w: int,
    target_h: int,
    profile: str = "original_gray",
) -> Image.Image:
    """Load an image, normalize EXIF orientation, convert to L, contain-fit once, and apply gray profile."""
    if profile not in VALID_GRAY_PROFILES:
        profile = "original_gray"

    with Image.open(path) as raw:
        oriented = ImageOps.exif_transpose(raw)
        if oriented.mode in ("RGBA", "LA") or (oriented.mode == "P" and "transparency" in oriented.info):
            rgba = oriented.convert("RGBA")
            bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            bg.paste(rgba, mask=rgba.split()[3])
            gray = bg.convert("L")
        else:
            gray = oriented.convert("L")

        # Scale once preserving aspect ratio (never crop or stretch)
        fitted = ImageOps.contain(gray, (target_w, target_h), method=Image.Resampling.LANCZOS)

    if profile == "contrast":
        fitted = ImageOps.autocontrast(fitted, cutoff=1)
        fitted = ImageEnhance.Contrast(fitted).enhance(1.12)
        fitted = fitted.filter(ImageFilter.UnsharpMask(radius=0.8, percent=90, threshold=4))
    elif profile == "dither":
        fitted = ImageOps.autocontrast(fitted, cutoff=1)
        # 16-level e-ink palette quantization with Floyd-Steinberg dithering (single pass)
        palette = []
        for i in range(16):
            v = round(i * 255 / 15)
            palette.extend((v, v, v))
        palette.extend([255, 255, 255] * (256 - 16))
        pal_img = Image.new("P", (1, 1))
        pal_img.putpalette(palette)
        fitted = fitted.convert("RGB").quantize(palette=pal_img, dither=Image.Dither.FLOYDSTEINBERG).convert("L")

    return fitted


def validate_rendered_frame(img: Image.Image) -> None:
    """Validate that a rendered frame is 600x800, mode L, and non-blank."""
    if img.size != (CANVAS_WIDTH, CANVAS_HEIGHT):
        raise RenderError(f"Expected {CANVAS_WIDTH}x{CANVAS_HEIGHT}, got {img.size}")
    if img.mode != "L":
        raise RenderError(f"Expected grayscale mode 'L', got {img.mode!r}")
    lo, hi = img.getextrema()
    if hi - lo < 16:
        raise RenderError(f"Rendered frame appears blank or flat (extrema={lo}..{hi})")


def encode_png(img: Image.Image) -> bytes:
    """Validate and encode a 600x800 grayscale Image into lossless PNG bytes."""
    validate_rendered_frame(img)
    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
