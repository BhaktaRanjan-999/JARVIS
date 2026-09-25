"""Intent router placeholder service.

[PLACEHOLDER] To route user commands between direct tools, workflows, and LLM reasoning.
"""

from typing import Any, Optional
from app.logging import get_logger

logger = get_logger("core.router")


class IntentRouter:
    """Classifies user input into intent categories (e.g. conversational, command, workflow)."""

    def route_intent(self, user_query: str) -> str:
        # Default route is to the brain conversational engine
        return "conversational"
