"""Local Multimodal Vision provider adapter (e.g. Ollama with llava/minicpm-v) for JARVIS Phase 13."""

import base64
import json
from pathlib import Path
from typing import Any, Optional, Union

from app.config.settings import AISettings, VisionSettings
from app.logging import get_logger
from app.vision.models import (
    ConfidenceLevel,
    ImageSourceType,
    VisionResult,
)
from app.vision.providers.base import BaseVisionProvider

logger = get_logger("vision.providers.local")


class LocalVisionProvider(BaseVisionProvider):
    """Local offline vision adapter using local models via Ollama or custom local server."""

    def __init__(self, vision_settings: VisionSettings, ai_settings: Optional[AISettings] = None):
        self.vision_settings = vision_settings
        self.ai_settings = ai_settings or AISettings()
        self.base_url = getattr(self.ai_settings, "ollama_base_url", "http://localhost:11434")

    @property
    def name(self) -> str:
        return "local"

    def is_available(self) -> bool:
        # Check if local endpoint is listening
        try:
            import urllib.request
            req = urllib.request.Request(f"{self.base_url}/api/version")
            with urllib.request.urlopen(req, timeout=1.0) as resp:
                return resp.status == 200
        except Exception:
            return False

    def _encode_image_b64(self, image_path: Union[str, Path]) -> str:
        with open(Path(image_path), "rb") as f:
            return base64.b64encode(f.read()).decode("utf-8")

    def analyze_image(
        self,
        image_path: Union[str, Path],
        prompt: Optional[str] = None,
        **kwargs: Any,
    ) -> VisionResult:
        if not self.is_available():
            return VisionResult(
                success=False,
                description="Local Vision model server unavailable at " + self.base_url,
                confidence=0.0,
                provider="local",
                error_message="Local server unreachable",
                image_path=str(image_path),
            )

        user_prompt = prompt or "Describe what is visible in this image."

        try:
            import urllib.request
            b64_img = self._encode_image_b64(image_path)
            payload = {
                "model": "llava",
                "prompt": user_prompt,
                "images": [b64_img],
                "stream": False,
            }

            req = urllib.request.Request(
                f"{self.base_url}/api/generate",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )

            with urllib.request.urlopen(req, timeout=self.vision_settings.processing_timeout_seconds) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            content = data.get("response", "")

            return VisionResult(
                success=True,
                description=content,
                confidence=0.85,
                provider="local",
                image_path=str(image_path),
            )

        except Exception as e:
            logger.error(f"Local vision error: {e}", event="local_vision_error")
            return VisionResult(
                success=False,
                description="Failed analyzing image with local model.",
                confidence=0.0,
                provider="local",
                error_message=str(e),
                image_path=str(image_path),
            )

    def describe_image(self, image_path: Union[str, Path]) -> VisionResult:
        return self.analyze_image(image_path, prompt="Describe what is currently visible in this image.")

    def extract_text(self, image_path: Union[str, Path]) -> VisionResult:
        return self.analyze_image(image_path, prompt="Transcribe all text visible in this image.")

    def detect_ui_elements(self, image_path: Union[str, Path]) -> VisionResult:
        return self.analyze_image(image_path, prompt="Identify and list all UI elements, buttons, and text fields.")

    def analyze_screen(self, screenshot_path: Union[str, Path], context: Optional[str] = None) -> VisionResult:
        return self.analyze_image(screenshot_path, prompt="Analyze this desktop screenshot.")

    def analyze_error(self, image_path: Union[str, Path], context: Optional[str] = None) -> VisionResult:
        return self.analyze_image(image_path, prompt="Identify any visible error messages or crash dialogs.")

    def analyze_document(self, image_path: Union[str, Path]) -> VisionResult:
        return self.analyze_image(image_path, prompt="Analyze this document.")

    def analyze_chart(self, image_path: Union[str, Path]) -> VisionResult:
        return self.analyze_image(image_path, prompt="Analyze this chart.")
