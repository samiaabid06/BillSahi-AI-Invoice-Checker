"""Read text with the PaddleOCR PP-OCR models, run by RapidOCR on ONNX Runtime.

This uses the PaddleOCR models without installing PaddlePaddle. It needs less memory, runs on the CPU
and does not conflict with PyTorch on Windows.
"""
import logging
import threading
from dataclasses import dataclass

import numpy as np


@dataclass
class Line:
    text: str
    score: float
    box: tuple[int, int, int, int]  # x0, y0, x1, y1 on a 0-1000 scale
    page: int = 0

    @property
    def cy(self) -> float:
        return (self.box[1] + self.box[3]) / 2

    @property
    def cx(self) -> float:
        return (self.box[0] + self.box[2]) / 2

    @property
    def height(self) -> int:
        return self.box[3] - self.box[1]


_engine = None
_lock = threading.Lock()


def _get_engine():
    global _engine
    if _engine is None:
        from rapidocr import RapidOCR

        logging.getLogger("RapidOCR").setLevel(logging.WARNING)
        _engine = RapidOCR()
        logging.getLogger("RapidOCR").setLevel(logging.WARNING)
    return _engine


def read_page(image: np.ndarray, page: int = 0) -> list[Line]:
    with _lock:  # One page at a time, to limit memory use.
        result = _get_engine()(image[:, :, ::-1])  # The engine expects BGR.
    if result.boxes is None:
        return []
    height, width = image.shape[:2]
    lines = []
    for quad, text, score in zip(result.boxes, result.txts, result.scores):
        if not text.strip():
            continue
        xs, ys = quad[:, 0] * 1000 / width, quad[:, 1] * 1000 / height
        box = tuple(int(min(1000, max(0, round(float(v))))) for v in (xs.min(), ys.min(), xs.max(), ys.max()))
        lines.append(Line(text.strip(), float(score), box, page))
    return sorted(lines, key=lambda line: (line.box[1], line.box[0]))
