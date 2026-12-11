# JARVIS AI Architecture & Command Processing System

This document outlines the architecture, component design, security policies, and integration models for the JARVIS AI Reasoning and Central Command-Routing Layer (Phase 7).

---

## 1. High-Level Architecture

The AI subsystem serves as the central brain of JARVIS, routing natural language commands from both text and voice inputs through a deterministic, security-first cognitive pipeline:

```mermaid
flowchart TD
    UserInput["User Input<br/>(Text UI or Voice STT)"] --> Normalizer["Input Normalizer<br/>(Whitespace, Empty check)"]
    Normalizer --> PendingCheck{"Pending Confirmation?"}
    
    PendingCheck -->|User Confirmed ('Yes' / 'Proceed')| ExecConfirmed["Execute Confirmed Tool"]
    PendingCheck -->|User Cancelled ('No' / 'Cancel')| CancelAction["Cancel Action & Inform User"]
    PendingCheck -->|None / Normal Command| ContextUpdate["Update Conversation Context<br/>(Append message & trim if needed)"]
    
    ContextUpdate --> SecCodeCheck{"Arbitrary Code Attempt?<br/>(exec, eval, cmd, powershell)"}
    SecCodeCheck -->|Yes| SecRefusal["Block with Safety Refusal<br/>[Never directly executed]"]
    SecCodeCheck -->|No| LLMQuery["Query AI Provider<br/>(System Prompt + History + Tool Declarations)"]
    
    LLMQuery --> IntentRouter{"Classified Intent"}
    
    IntentRouter -->|CONVERSATION| DirectChat["Conversational Reply"]
    IntentRouter -->|QUESTION| InformationalReply["Question Answer"]
    IntentRouter -->|CLARIFICATION_REQUIRED| AskClarification["Request User Clarification"]
    IntentRouter -->|MULTI_STEP_REQUEST| PlanExec["Multi-Step Plan Execution<br/>(Controlled Steps)"]
    IntentRouter -->|TOOL_ACTION| PermCheck{"Security Permission Check<br/>(SecurityManager)"}
    
    PermCheck -->|ADMIN Tier| AdminBlocked["Blocked: ADMIN not permitted"]
    PermCheck -->|Requires Confirmation| ConfManager["ConfirmationManager<br/>(Request user approval: 'Yes' / 'No')"]
    PermCheck -->|Authorized| ToolExec["Execute Tool via ToolRegistry"]
    
    ToolExec --> ToolResultCapture["Capture Structured ToolResult<br/>(Record in context)"]
    ToolResultCapture --> FinalLLM["Synthesize Natural Language Explanation"]
    
    DirectChat --> Output["User Output<br/>(UI Chat & TTS Voice)"]
    InformationalReply --> Output
    AskClarification --> Output
    PlanExec --> Output
    AdminBlocked --> Output
    ConfManager --> Output
    FinalLLM --> Output
    CancelAction --> Output
    SecRefusal --> Output
```

---

## 2. AI Provider Abstraction

The core application remains completely decoupled from specific AI vendors through the [`BaseAIProvider`](file:///c:/Users/Asus/Desktop/JARVIS-upgraded/app/ai/base.py) interface:

```python
class BaseAIProvider(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...
    @abstractmethod
    def is_available(self) -> bool: ...
    def supports_tools(self) -> bool: return True
    @abstractmethod
    def generate(self, messages, tools, system_instruction, **kwargs) -> ChatResponse: ...
    def generate_stream(self, messages, tools, system_instruction, **kwargs) -> Iterator[ChatChunk]: ...
    def execute_with_retry(self, func, max_retries, backoff_seconds) -> Any: ...
```

### Available Provider Adapters
1. **`MockAIProvider`** ([`app/ai/providers/mock.py`](file:///c:/Users/Asus/Desktop/JARVIS-upgraded/app/ai/providers/mock.py)):
   - Offline, deterministic testing adapter.
   - Accurately simulates conversation, informational questions, single-tool calls, multi-step plans, clarification prompts, confirmations, and fault injection (rate limits, timeouts, connection drops, malformed JSON).
2. **`OpenAIProvider`** ([`app/ai/providers/openai_provider.py`](file:///c:/Users/Asus/Desktop/JARVIS-upgraded/app/ai/providers/openai_provider.py)):
   - Connects to OpenAI API and OpenAI-compatible endpoints (`/v1/chat/completions`).
   - Supports native tool calling (`tools`, `tool_calls`), streaming responses, and automatic backoff retries.
3. **`GeminiProvider`** ([`app/ai/providers/gemini_provider.py`](file:///c:/Users/Asus/Desktop/JARVIS-upgraded/app/ai/providers/gemini_provider.py)):
   - Connects to Google Gemini API (`generateContent`) with system instruction and tool definitions.
4. **`AnthropicProvider`** ([`app/ai/providers/anthropic_provider.py`](file:///c:/Users/Asus/Desktop/JARVIS-upgraded/app/ai/providers/anthropic_provider.py)):
   - Connects to Anthropic Claude Messages API (`/v1/messages`).
5. **`OllamaProvider`** ([`app/ai/providers/ollama_provider.py`](file:///c:/Users/Asus/Desktop/JARVIS-upgraded/app/ai/providers/ollama_provider.py)):
   - Connects to local Ollama endpoints (`http://localhost:11434/api/chat`) for local offline inference.

---

## 3. Central Command Processor (`CommandProcessor`)

Both text input and speech input utilize the exact same centralized pipeline in [`app/ai/command_processor.py`](file:///c:/Users/Asus/Desktop/JARVIS-upgraded/app/ai/command_processor.py). The AI logic is never duplicated across input modalities.

### Intent Classification
JARVIS categorizes all user queries into structured intents:
- `CONVERSATION`: Social interactions and greetings ("Hello JARVIS, how are you?").
- `QUESTION`: Knowledge, factual questions, and system status queries ("What is Python?", "Is that normal?").
- `TOOL_ACTION`: Specific registered tool invocations ("Open Chrome", "Take a screenshot").
- `MULTI_STEP_REQUEST`: Compound workflows requiring planned multi-tool execution ("Open Chrome and search for FastAPI").
- `CLARIFICATION_REQUIRED`: Ambiguous user requests ("Open the project" when multiple exist).
- `CONFIRMATION_REQUIRED`: Protected or elevated operations awaiting user authorization ("Restart network adapter").
- `REFUSAL`: Forbidden arbitrary code injection, permission denials, or offline service states.

---

## 4. Multi-Turn Confirmation Mechanism

When an action requires confirmation (`CONFIRM_REQUIRED` or `SENSITIVE`), the AI engine initiates a structured confirmation request:

```text
This action requires confirmation:
restart_network(adapter='Ethernet')

Do you want me to continue?
```

- **Natural Approval**: The user can confirm via text or voice using words like `"Yes"`, `"Confirm"`, `"Proceed"`, `"Sure"`, `"Go ahead"`. JARVIS retrieves the pending action and executes the pre-approved tool.
- **Natural Cancellation**: The user can reject the operation using words like `"No"`, `"Cancel"`, `"Stop"`, `"Abort"`. JARVIS clears the pending request and notifies the user that the action was aborted.
- **Timeout Protection**: Pending confirmations automatically expire after 120 seconds if no response is received.

---

## 5. Security & Permission Boundaries

1. **Untrusted AI Model**:
   - The AI is strictly an **untrusted requester**. It can only formulate tool calls.
   - The application's [`SecurityManager`](file:///c:/Users/Asus/Desktop/JARVIS-upgraded/app/security/policy.py) and permission tiers (`READ`, `SAFE_EXECUTE`, `CONFIRM_REQUIRED`, `SENSITIVE`, `ADMIN`) are authoritative.
   - The model can never bypass permissions, self-grant privileges, or modify security configuration.
2. **Arbitrary Code Blocked**:
   - Direct execution of arbitrary Python (`exec`, `eval`), PowerShell, or CMD commands is intercepted and blocked before querying the AI.
   - Operating system actions can only be executed through registered, validated tools.
3. **Structured Audit Logging**:
   - Every command received, AI provider used, tool requested, permission evaluation, confirmation prompt, and execution result is recorded in the SQLite audit log.
   - API keys, credentials, and sensitive data are scrubbed before writing to logs.

---

## 6. Conversation Persistence & Context Tracking

The [`ConversationContextManager`](file:///c:/Users/Asus/Desktop/JARVIS-upgraded/app/ai/context.py) maintains multi-turn context:
- **Session Continuity**: On application startup, the manager automatically queries the database repository and resumes the most recent conversation session, preserving conversation history across app restarts.
- **Context Trimming**: In-memory message history is automatically trimmed to the configured maximum turns (default: 30 turns), ensuring prompts never overflow LLM context boundaries.
- **Entity Memory**: Automatically tracks active context variables (e.g. `active_app`, `last_search_query`) across turns, allowing natural references ("Is that normal?", "Search for FastAPI in active browser").

---

## 7. Configuration Reference

The following environment variables in `.env` configure the AI subsystem:

```ini
# AI Provider Selection
JARVIS_AI__PROVIDER=mock               # Options: mock, openai, gemini, anthropic, ollama
JARVIS_AI__MODEL=gpt-4o
JARVIS_AI__TEMPERATURE=0.7
JARVIS_AI__MAX_TOKENS=2048
JARVIS_AI__MAX_CONTEXT_TOKENS=4096
JARVIS_AI__TIMEOUT_SECONDS=30.0
JARVIS_AI__RETRY_COUNT=3
JARVIS_AI__STREAMING=false

# Provider API Credentials (Optional depending on provider)
JARVIS_AI__OPENAI_API_KEY=sk-...
JARVIS_AI__ANTHROPIC_API_KEY=sk-ant-...
JARVIS_AI__GEMINI_API_KEY=AIza...
JARVIS_AI__OLLAMA_BASE_URL=http://localhost:11434

# Personality Configuration
JARVIS_AI__ASSISTANT_NAME=JARVIS
JARVIS_AI__PERSONALITY=Professional, calm, helpful, concise, and slightly conversational.
JARVIS_AI__RESPONSE_STYLE=concise
JARVIS_AI__CONCISENESS=high
```

---

## 8. Verification & Testing

Run the full automated test suite (all 147 tests pass offline):

```powershell
python -m pytest tests/ -v
```

The dedicated test suite [`tests/test_ai_reasoning_and_command_pipeline.py`](file:///c:/Users/Asus/Desktop/JARVIS-upgraded/tests/test_ai_reasoning_and_command_pipeline.py) verifies all 18 mandatory scenarios:
1. Normal conversation
2. User questions
3. Tool selection
4. Tool execution
5. Tool result synthesis
6. Multiple tool calls (multi-step requests)
7. Tool failure handling without stack trace leakage
8. LLM failure handling without crashes
9. Permission denial of ADMIN actions
10. Confirmation requirement flow (approval and cancellation)
11. Multi-turn conversation context tracking
12. Voice-to-AI pipeline (Wake -> STT -> CommandProcessor -> TTS)
13. Text-to-AI pipeline
14. Streaming chunk generation
15. Invalid/phantom tool call handling
16. Malformed model response recovery
17. Network timeout handling
18. Rate limit exhaustion handling
