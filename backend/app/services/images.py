"""Open an uploaded file and clean each page: turn, straighten, and remove noise."""
from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
import pypdfium2 as pdfium
from PIL import Image, ImageOps

MAX_SIDE = 2200  # Keeps memory use low on an 8 GB laptop.
MIN_SIDE = 1400  # Small photos are enlarged, because OCR needs readable letters.
Image.MAX_IMAGE_PIXELS = 60_000_000


class UnreadableFile(Exception):
    """The message is shown to the user, so it says what to do next."""


def detect_type(data: bytes) -> str | None:
    """Use the real file content, not the file name."""
    if data[:5] == b"%PDF-":
        return "pdf"
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    return None


def load_pages(path: Path, max_pages: int) -> list[np.ndarray]:
    data = path.read_bytes()
    try:
        if detect_type(data) == "pdf":
            document = pdfium.PdfDocument(data)
            try:
                if len(document) > max_pages:
                    raise UnreadableFile(f"This PDF has {len(document)} pages. Upload a bill with {max_pages} pages or fewer.")
                pages = []
                for page in document:
                    scale = min(200 / 72, MAX_SIDE / max(page.get_size()))
                    pages.append(np.array(page.render(scale=scale).to_pil().convert("RGB")))
                return pages
            finally:
                document.close()
        with Image.open(BytesIO(data)) as image:
            if image.width * image.height > Image.MAX_IMAGE_PIXELS or min(image.size)<16:
                raise UnreadableFile("Unsupported image dimensions.")
            return [np.array(ImageOps.exif_transpose(image).convert("RGB"))]
    except UnreadableFile:
        raise
    except pdfium.PdfiumError as error:
        raise UnreadableFile("This PDF cannot be opened. It may be damaged or locked with a password.") from error
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        raise UnreadableFile("This image cannot be opened. Save it again as JPG or PNG and upload it.") from error


def _tilt(gray: np.ndarray) -> float:
    """Find the small angle at which the text rows are sharpest."""
    small = cv2.resize(gray, None, fx=700 / max(gray.shape), fy=700 / max(gray.shape), interpolation=cv2.INTER_AREA)
    ink = cv2.adaptiveThreshold(small, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 25, 12)
    height, width = ink.shape

    def score(angle: float) -> float:
        matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1)
        rows = cv2.warpAffine(ink, matrix, (width, height)).sum(axis=1, dtype=np.float64)
        return float(np.sum(np.diff(rows) ** 2))

    coarse = max(np.arange(-10, 10.1, 1.0), key=score)
    fine = max(np.arange(coarse - 1, coarse + 1.01, 0.25), key=score)
    return float(fine) if score(fine) > 1.05 * score(0) else 0.0


def clean_page(image: np.ndarray) -> np.ndarray:
    height, width = image.shape[:2]
    longest = max(height, width)
    if longest > MAX_SIDE or longest < MIN_SIDE:
        factor = (MAX_SIDE if longest > MAX_SIDE else MIN_SIDE) / longest
        image = cv2.resize(image, None, fx=factor, fy=factor, interpolation=cv2.INTER_AREA if factor < 1 else cv2.INTER_CUBIC)
        height, width = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    angle = _tilt(gray)
    if abs(angle) >= 0.5:
        matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1)
        image = cv2.warpAffine(image, matrix, (width, height), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    noise = float(np.median(np.abs(gray.astype(np.int16) - cv2.medianBlur(gray, 3))))
    return cv2.medianBlur(image, 3) if noise >= 4 else image


def quality_issue(pages: list[np.ndarray]) -> str | None:
    for i,page in enumerate(pages,1):
        gray = cv2.cvtColor(page,cv2.COLOR_RGB2GRAY)
        if gray.std()<10 or cv2.Laplacian(gray,cv2.CV_32F).var()<8:
            return f"Page {i} has weak contrast or blurred edges. Request a sharper original."
    return None
