"""OCR. 엔진은 OcrEngine 인터페이스로 교체할 수 있다 (기본 EasyOCR)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from PIL import Image

from .config import OcrConfig


@dataclass
class TextBox:
    text: str
    left: float
    top: float
    right: float
    bottom: float
    confidence: float

    @property
    def height(self) -> float:
        return self.bottom - self.top

    @property
    def center_y(self) -> float:
        return (self.top + self.bottom) / 2


class OcrEngine(Protocol):
    def read(self, img: Image.Image) -> list[TextBox]: ...


class EasyOcrEngine:
    """신뢰도로 거르지 않고 모두 돌려준다. 이름 줄은 신뢰도가 낮아도 위치로 찾을 수 있어서,
    거르기는 parser 가 본문에만 적용한다."""

    def __init__(self, languages: list[str], gpu: bool = False):
        import easyocr  # 첫 실행 때 모델을 내려받는다

        self.reader = easyocr.Reader(languages, gpu=gpu, verbose=False)

    def read(self, img: Image.Image) -> list[TextBox]:
        import numpy as np

        boxes = []
        for pts, text, conf in self.reader.readtext(np.array(img)):
            if not text.strip():
                continue
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            boxes.append(TextBox(text.strip(), min(xs), min(ys), max(xs), max(ys), float(conf)))
        return boxes


def build_ocr(cfg: OcrConfig) -> OcrEngine:
    if cfg.engine == "easyocr":
        return EasyOcrEngine(cfg.languages, cfg.gpu)
    raise ValueError(f"알 수 없는 OCR 엔진: {cfg.engine}")
