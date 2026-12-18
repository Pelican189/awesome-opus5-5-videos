"""Text recognition. Uses the OCR engine built into Windows 10/11 (nothing
extra to install); falls back to Tesseract if that's what you have."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class Word:
    text: str
    x: float
    y: float
    w: float
    h: float

    @property
    def cy(self) -> float:
        return self.y + self.h / 2


def _prep(img: np.ndarray, scale: float) -> np.ndarray:
    """Upscale small crops: OCR engines read big text much better."""
    if scale != 1:
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    return img


class WindowsOCR:
    name = "Windows OCR"

    def __init__(self):
        try:  # the split 'winrt-*' packages (Python 3.9+)
            from winrt.windows.media.ocr import OcrEngine
            from winrt.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat, BitmapAlphaMode
            from winrt.windows.storage.streams import DataWriter
        except ImportError:  # the older all-in-one 'winsdk' package
            from winsdk.windows.media.ocr import OcrEngine
            from winsdk.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat, BitmapAlphaMode
            from winsdk.windows.storage.streams import DataWriter
        self._SoftwareBitmap = SoftwareBitmap
        self._fmt = BitmapPixelFormat.BGRA8
        self._alpha = BitmapAlphaMode.PREMULTIPLIED
        self._DataWriter = DataWriter
        self._engine = OcrEngine.try_create_from_user_profile_languages()
        if self._engine is None:
            raise RuntimeError("No Windows OCR language installed (Settings > Time & language > Language).")
        self._loop = asyncio.new_event_loop()

    def read(self, img: np.ndarray, scale: float = 3.0) -> list[Word]:
        big = _prep(img, scale)
        bgra = cv2.cvtColor(big, cv2.COLOR_BGR2BGRA)
        h, w = bgra.shape[:2]
        writer = self._DataWriter()
        writer.write_bytes(bgra.tobytes())
        bmp = self._SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(), self._fmt, w, h, self._alpha)
        result = self._loop.run_until_complete(self._engine.recognize_async(bmp))
        words = []
        for line in result.lines:
            for wd in line.words:
                r = wd.bounding_rect
                words.append(Word(wd.text, r.x / scale, r.y / scale, r.width / scale, r.height / scale))
        return words


class TesseractOCR:
    name = "Tesseract"

    def __init__(self):
        import pytesseract

        pytesseract.get_tesseract_version()  # raises if not installed
        self._t = pytesseract

    def read(self, img: np.ndarray, scale: float = 3.0) -> list[Word]:
        big = cv2.cvtColor(_prep(img, scale), cv2.COLOR_BGR2RGB)
        d = self._t.image_to_data(big, output_type=self._t.Output.DICT, config="--psm 6")
        out = []
        for i, t in enumerate(d["text"]):
            if t.strip():
                out.append(Word(t.strip(), d["left"][i] / scale, d["top"][i] / scale,
                                d["width"][i] / scale, d["height"][i] / scale))
        return out


def make_engine():
    errors = []
    for cls in (WindowsOCR, TesseractOCR):
        try:
            return cls()
        except Exception as e:  # noqa: BLE001
            errors.append(f"{cls.name}: {e}")
    raise RuntimeError("No OCR engine available. " + " | ".join(errors))


def text_of(words: list[Word]) -> str:
    return " ".join(w.text for w in words)
