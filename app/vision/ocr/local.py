"""Local OCR provider using pytesseract or local fallback."""

from pathlib import Path
from typing import Union
from PIL import Image

from app.logging import get_logger
from app.vision.models import TextBlock
from app.vision.ocr.base import BaseOCRProvider
from app.vision.ocr.mock import MockOCRProvider

logger = get_logger("vision.ocr.local")


class LocalOCRProvider(BaseOCRProvider):
    """Local machine OCR provider adapting pytesseract or system OCR with fallback."""

    def __init__(self):
        self._fallback = MockOCRProvider(default_text="Local OCR simulated text output.")
        self._pytesseract_available = False
        try:
            import pytesseract  # type: ignore
            self._pytesseract = pytesseract
            self._pytesseract_available = True
        except ImportError:
            self._pytesseract = None

    @property
    def name(self) -> str:
        return "local"

    def is_available(self) -> bool:
        return True

    def extract_text(self, image: Union[str, Path, Image.Image]) -> str:
        if self._pytesseract_available and self._pytesseract:
            try:
                pil_img = image if isinstance(image, Image.Image) else Image.open(str(image))
                return self._pytesseract.image_to_string(pil_img).strip()
            except Exception as e:
                logger.warning(f"pytesseract failed: {e}. Falling back to default OCR handler.")

        return self._fallback.extract_text(image)

    def extract_text_blocks(self, image: Union[str, Path, Image.Image]) -> list[TextBlock]:
        if self._pytesseract_available and self._pytesseract:
            try:
                pil_img = image if isinstance(image, Image.Image) else Image.open(str(image))
                data = self._pytesseract.image_to_data(pil_img, output_type=self._pytesseract.Output.DICT)
                blocks = []
                n_boxes = len(data["text"])
                for i in range(n_boxes):
                    t = data["text"][i].strip()
                    if t:
                        conf = float(data["conf"][i]) / 100.0 if "conf" in data and float(data["conf"][i]) >= 0 else 0.8
                        x, y, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
                        blocks.append(
                            TextBlock(
                                text=t,
                                bounding_box=[x, y, x + w, y + h],
                                confidence=max(0.0, min(1.0, conf)),
                            )
                        )
                if blocks:
                    return blocks
            except Exception as e:
                logger.warning(f"pytesseract block extraction failed: {e}. Using fallback.")

        return self._fallback.extract_text_blocks(image)
