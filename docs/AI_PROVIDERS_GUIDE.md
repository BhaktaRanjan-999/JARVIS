# Guide: Adding an AI Provider to JARVIS

JARVIS is provider-agnostic and supports commercial API providers, local self-hosted models, or offline mock providers.

---

## 1. Provider Interface

All providers must subclass `app.ai.base.BaseAIProvider`:

```python
from abc import ABC, abstractmethod
from typing import Any, Optional
from app.ai.models import ChatMessage, ChatResponse


class BaseAIProvider(ABC):

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider identifier (e.g. 'openai', 'gemini', 'ollama')."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if credentials and connectivity are validated."""
        pass

    @abstractmethod
    def generate(
        self,
        messages: list[ChatMessage],
        tools: Optional[list[dict[str, Any]]] = None,
        **kwargs: Any,
    ) -> ChatResponse:
        """Synchronously generate completion, handling function declarations if provided."""
        pass
```

---

## 2. Implementing a Local Ollama Provider

Create `app/ai/providers/ollama_provider.py`:

```python
import json
import urllib.request
from typing import Any, Optional
from app.ai.base import BaseAIProvider
from app.ai.models import ChatMessage, ChatResponse
from app.config.settings import AISettings
from app.logging import get_logger

logger = get_logger("ai.ollama")


class OllamaProvider(BaseAIProvider):
    """Local inference provider via Ollama HTTP API."""

    def __init__(self, settings: AISettings):
        self.settings = settings
        self.endpoint = f"{settings.ollama_base_url}/api/chat"

    @property
    def name(self) -> str:
        return "ollama"

    def is_available(self) -> bool:
        try:
            req = urllib.request.Request(f"{self.settings.ollama_base_url}/api/tags", method="GET")
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                return resp.status == 200
        except Exception:
            return False

    def generate(
        self,
        messages: list[ChatMessage],
        tools: Optional[list[dict[str, Any]]] = None,
        **kwargs: Any,
    ) -> ChatResponse:
        payload = {
            "model": self.settings.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
        }
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(self.endpoint, data=data, headers={"Content-Type": "application/json"})

        with urllib.request.urlopen(req, timeout=self.settings.timeout_seconds) as resp:
            res_json = json.loads(resp.read().decode("utf-8"))
            msg = res_json.get("message", {}).get("content", "")
            return ChatResponse(content=msg, finish_reason="stop")
```

---

## 3. Registering the Provider in the Factory

In `app/ai/providers/factory.py`:

```python
from app.ai.providers.ollama_provider import OllamaProvider

def get_ai_provider(settings: AISettings) -> BaseAIProvider:
    provider_name = settings.provider.lower()
    
    if provider_name == "ollama":
        provider = OllamaProvider(settings)
        if provider.is_available():
            return provider
        logger.warning("Ollama provider offline, falling back to Mock provider.")
        return MockAIProvider()
    ...
```

---

## 4. Configuration in `.env`

```ini
JARVIS_AI__PROVIDER=ollama
JARVIS_AI__MODEL=llama3.2
JARVIS_AI__OLLAMA_BASE_URL=http://localhost:11434
```
