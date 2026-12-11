"""Standard exceptions for the AI subsystem."""


class AIError(Exception):
    """Base exception for all AI reasoning and provider errors."""
    pass


class AIProviderError(AIError):
    """Raised when an external or local AI model provider fails."""
    pass


class AIRateLimitError(AIProviderError):
    """Raised when the AI provider rate limit is exceeded."""
    pass


class AIAuthenticationError(AIProviderError):
    """Raised when AI provider credentials or API keys are invalid or missing."""
    pass


class AIConnectionError(AIProviderError):
    """Raised when network connectivity to AI provider fails (no internet, host unreachable)."""
    pass


class AITimeoutError(AIProviderError):
    """Raised when an AI request times out."""
    pass


class AIModelError(AIProviderError):
    """Raised when the requested model is invalid, unavailable, or returned a malformed response."""
    pass


class AIContextLengthError(AIProviderError):
    """Raised when conversation history or prompt exceeds model context limits."""
    pass


class AIToolCallParseError(AIError):
    """Raised when tool call arguments or syntax cannot be parsed from the model response."""
    pass


class AIToolExecutionError(AIError):
    """Raised when a tool requested by the AI fails execution."""
    pass
