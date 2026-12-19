"""Resize and compress an uploaded profile photo so the saved file is small.

Any supported image (phone photos, screenshots, transparent PNGs) is turned into a
JPEG whose longest side is at most MAX_PHOTO_SIDE and whose size is at most 1 MB.
"""
import io

from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "GIF", "BMP", "TIFF"}
MAX_PHOTO_SIDE = 1024
TARGET_BYTES = 1024 * 1024
QUALITIES = (85, 75, 65, 55, 45, 35)
BAD_IMAGE = "Use a valid PNG, JPG, GIF, WebP or BMP image."


class PhotoError(ValueError):
    """The uploaded file cannot be used as a profile photo."""


def _to_rgb(image):
    if image.mode == "RGB":
        return image
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return image.convert("RGB")


def prepare_profile_photo(data, max_bytes=TARGET_BYTES, max_side=MAX_PHOTO_SIDE):
    """Return JPEG bytes for an uploaded image, at most max_bytes large."""
    if not data:
        raise PhotoError("Choose a photo to upload first.")
    try:
        with Image.open(io.BytesIO(data)) as opened:
            if getattr(opened, "format", None) not in ALLOWED_FORMATS:
                raise PhotoError(BAD_IMAGE)
            image = ImageOps.exif_transpose(opened)
            image = _to_rgb(image)
            image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
            while True:
                for quality in QUALITIES:
                    buffer = io.BytesIO()
                    image.save(buffer, format="JPEG", quality=quality, optimize=True)
                    if buffer.tell() <= max_bytes:
                        return buffer.getvalue()
                width, height = image.size
                shrunk = (max(1, int(width * 0.8)), max(1, int(height * 0.8)))
                if shrunk == (width, height):
                    return buffer.getvalue()
                image = image.resize(shrunk, Image.Resampling.LANCZOS)
    except PhotoError:
        raise
    except Image.DecompressionBombError:
        raise PhotoError("That image is too large to process.") from None
    except (UnidentifiedImageError, OSError, ValueError):
        raise PhotoError(BAD_IMAGE) from None
