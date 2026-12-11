"""OpenAI Multimodal Vision provider adapter for JARVIS Phase 13."""

import base64
import json
from pathlib import Path
from typing import Any, Optional, Union

from app.config.settings import AISettings, VisionSettings
from app.logging import get_logger
from app.vision.models import (
    ConfidenceLevel,
    ImageSourceType,
    TextBlock,
    UIElement,
    UIElementType,
    VisionResult,
)
from app.vision.providers.base import BaseVisionProvider

logger = get_logger("vision.providers.openai")


class OpenAIVisionProvider(BaseVisionProvider):
    """Adapter sending images to OpenAI multimodal models (gpt-4o) with security guards."""

    def __init__(self, vision_settings: VisionSettings, ai_settings: Optional[AISettings] = None):
        self.vision_settings = vision_settings
        self.ai_settings = ai_settings or AISettings()
        self.model = getattr(self.ai_settings, "model", "gpt-4o")

    @property
    def name(self) -> str:
        return "openai"

    def is_available(self) -> bool:
        api_key = getattr(self.ai_settings, "openai_api_key", None) or getattr(self.ai_settings, "api_key", None)
        return bool(api_key and api_key.strip())

    def _encode_image_b64(self, image_path: Union[str, Path]) -> tuple[str, str]:
        p = Path(image_path)
        ext = p.suffix.lower().lstrip(".")
        mime = "jpeg" if ext in ("jpg", "jpeg") else ext
        with open(p, "rb") as f:
            encoded = base64.b64encode(f.read()).decode("utf-8")
        return encoded, f"image/{mime}"

    def _check_cloud_permission(self) -> None:
        if not self.vision_settings.external_provider_permission:
            raise PermissionError(
                "External cloud vision upload is disabled by privacy policy. "
                "Set JARVIS_VISION__EXTERNAL_PROVIDER_PERMISSION=true to permit transmission of images to OpenAI."
            )

    def analyze_image(
        self,
        image_path: Union[str, Path],
        prompt: Optional[str] = None,
        **kwargs: Any,
    ) -> VisionResult:
        self._check_cloud_permission()

        if not self.is_available():
            return VisionResult(
                success=False,
                description="OpenAI Vision unavailable: API key not configured.",
                confidence=0.0,
                provider="openai",
                error_message="API key not configured",
            )

        system_instruction = (
            "You are the visual cortex for JARVIS Desktop Assistant. "
            "Analyze the provided image thoroughly. Describe what is visible, list visible text, "
            "identify any error messages or warnings, and detect key UI elements. "
            "Be precise and never invent or hallucinate information that is not visible."
        )

        user_prompt = prompt or "Describe what is visible in this image in detail."

        try:
            b64_str, mime_type = self._encode_image_b64(image_path)
            # Standard OpenAI client integration
            import urllib.request
            api_key = getattr(self.ai_settings, "openai_api_key", None) or getattr(self.ai_settings, "api_key", None)

            payload = {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system_instruction},
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": user_prompt},
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:{mime_type};base64,{b64_str}"},
                            },
                        ],
                    },
                ],
                "max_tokens": 1000,
            }

            req = urllib.request.Request(
                "https://api.openai.com/v1/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {api_key}",
                },
                method="POST",
            )

            with urllib.request.urlopen(req, timeout=self.vision_settings.processing_timeout_seconds) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            content = data["choices"][0]["message"]["content"]

            return VisionResult(
                success=True,
                description=content,
                confidence=0.90,
                provider="openai",
                image_path=str(image_path),
            )

        except Exception as e:
            logger.error(f"OpenAI Vision request failed: {e}", event="openai_vision_error")
            return VisionResult(
                success=False,
                description="Failed to analyze image with OpenAI Vision.",
                confidence=0.0,
                provider="openai",
                error_message=str(e),
                image_path=str(image_path),
            )

    def describe_image(self, image_path: Union[str, Path]) -> VisionResult:
        return self.analyze_image(image_path, prompt="Describe what is currently visible in this image.")

    def extract_text(self, image_path: Union[str, Path]) -> VisionResult:
        return self.analyze_image(image_path, prompt="Extract and transcribe all text visible in this image exactly as written.")

    def detect_ui_elements(self, image_path: Union[str, Path]) -> VisionResult:
        return self.analyze_image(image_path, prompt="Identify and list all UI elements, buttons, text fields, checkboxes, dialogs, and menus visible.")

    def analyze_screen(self, screenshot_path: Union[str, Path], context: Optional[str] = None) -> VisionResult:
        prompt = f"Analyze this Windows desktop screenshot. Context: {context or 'General inspection'}. List open windows, active apps, and layout."
        return self.analyze_image(screenshot_path, prompt=prompt)

    def analyze_error(self, image_path: Union[str, Path], context: Optional[str] = None) -> VisionResult:
        prompt = f"Identify and analyze any technical errors, exception traces, or warning dialogs visible. Context: {context or 'Error diagnostic'}."
        return self.analyze_image(image_path, prompt=prompt)

    def analyze_document(self, image_path: Union[str, Path]) -> VisionResult:
        return self.analyze_image(image_path, prompt="Analyze this document. Transcribe sections and summarize key information.")

    def analyze_chart(self, image_path: Union[str, Path]) -> VisionResult:
        return self.analyze_image(image_path, prompt="Analyze this chart/graph. Identify chart type, axes, labels, data trends, and key insights.")
