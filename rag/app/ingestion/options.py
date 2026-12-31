"""What every file reader shares: the options, the limits, and how pictures travel."""

import io
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from langchain_core.documents import Document
from PIL import Image, ImageOps, UnidentifiedImageError

# (image bytes, MIME type, what is around it) → a description, or "" to skip the image
Describer = Callable[[bytes, str, str], str]

MIN_IMAGE_SIDE = 100  # pixels: smaller images are icons and logos, not worth a description
MAX_IMAGE_SIDE = 1024  # bigger images are shrunk first: fewer tokens, same answer
SCAN_SIDE = 1600  # a scanned page has small print
Image.MAX_IMAGE_PIXELS = 50_000_000  # twice this many is refused: a "picture bomb"


class Unreadable(Exception):
    """The file is the problem. The message is for its owner."""


@dataclass
class LoadOptions:
    pdf_parser: str = "layout"  # "text": plain text · "layout": tables are found too
    describe: Describer | None = None  # None: pictures are skipped
    pictures: bool = False  # collect pictures, for `describe` or for the parent process
    max_pages: int = 300  # PDF pages, or slides
    max_rows: int = 5_000  # table rows in a file
    max_pictures: int = 40  # pictures and scanned pages in a file: one model call each
    note: Callable[[str], None] = field(default=lambda text: None)  # what was left out
    taken: int = 0  # pictures collected so far

    def __post_init__(self):
        self.pictures = self.pictures or self.describe is not None


def base_metadata(path: Path) -> dict:
    return {"source": path.name, "file_type": path.suffix.lower().lstrip("."),
            "content_type": "text"}  # or "table", "image"


def picture_document(picture: bytes | Image.Image, meta: dict, context: str,
                     options: LoadOptions, scan: bool = False) -> Document | None:
    """A picture on its way to the vision model (loaders.describe_pictures). None: not worth it,
    or one too many."""
    try:
        image = Image.open(io.BytesIO(picture)) if isinstance(picture, bytes) else picture
        if min(image.size) < MIN_IMAGE_SIDE:
            return None
        if options.taken >= options.max_pictures:
            if options.taken == options.max_pictures:
                options.taken += 1
                options.note(f"Only the first {options.max_pictures} pictures and scanned pages "
                             "were read.")
            return None
        side = SCAN_SIDE if scan else MAX_IMAGE_SIDE
        image = ImageOps.exif_transpose(image)  # a phone photo may be stored sideways
        image = image.convert("RGBA" if "A" in image.getbands() and not scan else "RGB")
        image.thumbnail((side, side))  # keeps the proportions
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG" if scan else "PNG", quality=85)
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError):
        return None  # one broken picture doesn't spoil the document
    options.taken += 1
    return Document("", metadata={
        **meta, "content_type": "text" if scan else "image", "picture": buffer.getvalue(),
        "mime": "image/jpeg" if scan else "image/png", "context": context})
