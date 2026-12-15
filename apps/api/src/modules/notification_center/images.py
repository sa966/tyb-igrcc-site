"""
Club news photo processing: decode an uploaded image once with Pillow and
re-encode it as JPEG variants (1600px for detail/hero, 600px for cards and
thumbnails).

Re-encoding also strips EXIF/GPS metadata from staff phone photos and means
only bytes Pillow itself produced are ever stored.
"""
import io
from typing import Dict, List, Tuple

from PIL import Image, ImageOps, UnidentifiedImageError

VARIANT_WIDTHS: Tuple[int, ...] = (1600, 600)
# Refuse decompression bombs well before Pillow's own (warning-only) limit.
MAX_PIXELS = 40_000_000
JPEG_QUALITY = 82


class ImageProcessingError(ValueError):
    pass


def _flatten(img: Image.Image) -> Image.Image:
    """RGB on a white background (JPEG has no alpha)."""
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.split()[-1])
        return background
    return img.convert("RGB")


def build_variants(data: bytes, widths: Tuple[int, ...] = VARIANT_WIDTHS) -> List[Dict[str, object]]:
    """Return [{width, height, bytes}] per requested width (never upscaled)."""
    try:
        with Image.open(io.BytesIO(data)) as probe:
            if probe.width * probe.height > MAX_PIXELS:
                raise ImageProcessingError("Image is too large (max 40 megapixels)")
            probe.verify()
        img = Image.open(io.BytesIO(data))
        img.seek(0)  # first frame of an animated GIF/WebP
        img.load()
    except ImageProcessingError:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, SyntaxError, ValueError):
        raise ImageProcessingError("The file isn't a readable image")

    img = _flatten(ImageOps.exif_transpose(img))
    variants = []
    for width in widths:
        variant = img.copy()
        if variant.width > width:
            height = max(1, round(variant.height * width / variant.width))
            variant = variant.resize((width, height), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        variant.save(out, format="JPEG", quality=JPEG_QUALITY, optimize=True, progressive=True)
        variants.append({"width": variant.width, "height": variant.height, "bytes": out.getvalue()})
    return variants
