"""Mock / offline AI provider for deterministic testing, rule evaluation, and fallback."""

from collections import deque
from typing import Any, Iterator, Optional
from app.ai.base import BaseAIProvider
from app.ai.exceptions import AIError, AIProviderError
from app.ai.models import ChatChunk, ChatMessage, ChatResponse, ToolCall
from app.logging import get_logger

logger = get_logger("ai.mock")


class MockAIProvider(BaseAIProvider):
    """Offline mock AI provider supporting deterministic responses, tool calls, streaming, and error injection."""

    def __init__(self, default_reply: str = "JARVIS systems operational. Foundation active."):
        self.default_reply = default_reply
        self._canned_responses: deque[ChatResponse] = deque()
        self._injected_error: Optional[Exception] = None
        self._malformed_next: bool = False
        self.call_count: int = 0
        self.last_messages: list[ChatMessage] = []

    @property
    def name(self) -> str:
        return "mock"

    def is_available(self) -> bool:
        return True

    def supports_tools(self) -> bool:
        return True

    def queue_response(self, response: ChatResponse) -> None:
        """Queue a predetermined response to return on the next generate() call."""
        self._canned_responses.append(response)

    def set_error(self, error: Optional[Exception]) -> None:
        """Inject an exception to be raised on subsequent generate calls."""
        self._injected_error = error

    def set_malformed(self, malformed: bool = True) -> None:
        """Trigger a malformed response on the next call for parser testing."""
        self._malformed_next = malformed

    def generate(
        self,
        messages: list[ChatMessage],
        tools: Optional[list[dict[str, Any]]] = None,
        system_instruction: Optional[str] = None,
        **kwargs: Any,
    ) -> ChatResponse:
        self.call_count += 1
        self.last_messages = list(messages)

        # Check for injected fault
        if self._injected_error:
            err = self._injected_error
            self._injected_error = None
            raise err

        # Check for malformed response simulation
        if self._malformed_next:
            self._malformed_next = False
            # Return an invalid structure with no content and malformed tool call
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="", arguments={"corrupt": True})],
                finish_reason="malformed",
            )

        # Check for queued response
        if self._canned_responses:
            return self._canned_responses.popleft()

        # Check if responding directly to a tool execution result (role == "tool")
        if messages and messages[-1].role == "tool":
            last_tool_msg = messages[-1]
            return ChatResponse(
                content=f"JARVIS: The operation completed with output: {last_tool_msg.content}",
                finish_reason="stop",
            )

        # Parse user command from recent messages
        last_user_msg = next((m for m in reversed(messages) if m.role == "user"), None)
        user_text = (last_user_msg.content if last_user_msg else "").strip()
        user_lower = user_text.lower()

        logger.info(f"Mock AI evaluating user prompt: '{user_text}'", event="mock_evaluation")

        # Phase 11: Task, Reminder, Timer, and Automation Triggers
        if user_lower.startswith("remind me") or "set a reminder" in user_lower or "set reminder" in user_lower:
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="create_reminder", arguments={"query": user_text})],
                finish_reason="tool_calls",
            )

        if any(kw in user_lower for kw in ["show my reminders", "list reminders", "what reminders do i have", "my reminders"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="list_reminders", arguments={})],
                finish_reason="tool_calls",
            )

        if user_lower.startswith("cancel reminder ") or user_lower.startswith("delete reminder "):
            target = re.sub(r"^(?:cancel|delete)\s+reminder\s+", "", user_text, flags=re.IGNORECASE).strip(" .?!\"'")
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="cancel_reminder", arguments={"reminder_id": target})],
                finish_reason="tool_calls",
            )

        if any(kw in user_lower for kw in ["set a timer", "start a timer", "set timer"]):
            # Extract duration
            duration = 15.0
            unit = "minutes"
            m = re.search(r"(\d+(?:\.\d+)?)\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?)", user_lower)
            if m:
                duration = float(m.group(1))
                unit = m.group(2)
            label = "Timer"
            for_m = re.search(r"for\s+([a-zA-Z\s]+)$", user_text)
            if for_m and not re.search(r"\d", for_m.group(1)):
                label = for_m.group(1).strip()
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="set_timer", arguments={"duration": duration, "unit": unit, "label": label})],
                finish_reason="tool_calls",
            )

        if any(kw in user_lower for kw in ["show my timers", "list timers", "list active timers", "what timers"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="list_timers", arguments={})],
                finish_reason="tool_calls",
            )

        if user_lower.startswith("cancel timer"):
            target = re.sub(r"^cancel\s+timer\s*", "", user_text, flags=re.IGNORECASE).strip(" .?!\"'")
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="cancel_timer", arguments={"timer_id": target or "Timer"})],
                finish_reason="tool_calls",
            )

        if any(kw in user_lower for kw in ["create a task", "create task", "add a task", "add task"]):
            title = re.sub(r"^(?:create|add)\s+(?:a\s+)?task(?:\s+to|\s+called)?\s*", "", user_text, flags=re.IGNORECASE).strip(" .?!\"'")
            priority = 1
            if "critical" in user_lower:
                priority = 4
            elif "high priority" in user_lower:
                priority = 3
            elif "medium priority" in user_lower:
                priority = 2
            # Clean priority keyword from title
            title = re.sub(r"\s+with\s+(?:high|medium|low|critical)\s+priority", "", title, flags=re.IGNORECASE)
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="create_task", arguments={"title": title, "priority": priority})],
                finish_reason="tool_calls",
            )

        if any(kw in user_lower for kw in ["show my tasks", "list my tasks", "list tasks", "what are my tasks", "what's due today", "what is due today", "my tasks"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="list_tasks", arguments={})],
                finish_reason="tool_calls",
            )

        if any(kw in user_lower for kw in ["mark task complete", "complete task", "mark task as done", "finish task"]):
            target = re.sub(r"^(?:mark\s+task\s+complete|complete\s+task|mark\s+task\s+as\s+done|finish\s+task)\s*", "", user_text, flags=re.IGNORECASE).strip(" .?!\"'")
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="update_task", arguments={"task_id": target or "1", "status": "completed"})],
                finish_reason="tool_calls",
            )

        if "cpu stays above" in user_lower or "cpu above" in user_lower:
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="create_automation", arguments={
                    "name": "High CPU Alert",
                    "trigger_type": "interval",
                    "action_type": "notification",
                    "action_payload": {"title": "CPU Alert", "message": "CPU usage exceeds threshold"},
                    "condition_config": {"cpu_above": 90.0},
                    "description": "Notify when CPU stays above 90%",
                })],
                finish_reason="tool_calls",
            )

        if "server goes offline" in user_lower:
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="create_automation", arguments={
                    "name": "Dev Server Monitor",
                    "trigger_type": "interval",
                    "action_type": "notification",
                    "action_payload": {"title": "Server Alert", "message": "Development server went offline"},
                    "condition_config": {"process_not_running": "python.exe"},
                    "description": "Notify when development server goes offline",
                })],
                finish_reason="tool_calls",
            )

        if any(kw in user_lower for kw in ["list automations", "show automations", "my automations"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="list_automations", arguments={})],
                finish_reason="tool_calls",
            )

        # Phase 12: Developer / Coding Agent Commands
        if any(kw in user_lower for kw in ["analyze my project", "analyze this project", "analyze the project", "analyze project"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="analyze_project", arguments={})],
                finish_reason="tool_calls",
            )

        if any(kw in user_lower for kw in ["run the tests", "run the backend tests", "run tests", "run backend tests", "execute tests"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="run_project_tests", arguments={})],
                finish_reason="tool_calls",
            )

        if "explain this error message" not in user_lower and any(kw in user_lower for kw in ["why is the backend failing", "explain this error", "what's causing the build failure", "what is causing the build failure", "diagnose error"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="diagnose_error", arguments={"error_text": user_text})],
                finish_reason="tool_calls",
            )

        if "find where authentication is implemented" in user_lower or "where is jwt authentication implemented" in user_lower:
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="search_code", arguments={"query": "jwt"})],
                finish_reason="tool_calls",
            )

        if "find the login endpoint" in user_lower:
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="search_code", arguments={"query": "/login"})],
                finish_reason="tool_calls",
            )

        if "find all references to customer_id" in user_lower:
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="search_code", arguments={"query": "customer_id"})],
                finish_reason="tool_calls",
            )

        if "where is the database connection configured" in user_lower:
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="search_code", arguments={"query": "database"})],
                finish_reason="tool_calls",
            )

        if any(kw in user_lower for kw in ["check the git status", "check git status", "git status"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="git_status", arguments={})],
                finish_reason="tool_calls",
            )

        if any(kw in user_lower for kw in ["show me the git changes", "show git changes", "review my recent changes", "review recent changes"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="git_diff", arguments={})],
                finish_reason="tool_calls",
            )

        if "run the frontend build" in user_lower:
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="run_terminal_command", arguments={"command": "npm run build"})],
                finish_reason="tool_calls",
            )

        # 1. Clarification Request Trigger
        if any(kw in user_lower for kw in ["do that thing", "open it", "run that"]):
            return ChatResponse(
                content="Could you please clarify which application or project you would like me to process?",
                finish_reason="stop",
            )

        # 2. Multi-Step Request Trigger (e.g. 'Open Chrome and search for FastAPI')
        if "open chrome" in user_lower and "search" in user_lower:
            query = "FastAPI"
            if "search for" in user_lower:
                query = user_text.split("search for", 1)[1].strip(" .?!\"'")
            return ChatResponse(
                content="I have prepared a multi-step execution plan for your request.",
                tool_calls=[
                    ToolCall(name="launch_app", arguments={"app_name": "chrome"}),
                    ToolCall(name="browser_navigate", arguments={"url": "https://www.google.com", "browser": "chrome"}),
                    ToolCall(name="browser_search", arguments={"query": query, "engine": "google"}),
                ],
                finish_reason="tool_calls",
            )

        # Phase 10: Long-Term Memory & Personalization Triggers
        if any(kw in user_lower for kw in ["where is my main coding project", "where is my coding project", "where is my project", "where is the project located"]):
            sys_lower = (system_instruction or "").lower()
            if "d:\\projects" in sys_lower or "d:/projects" in sys_lower:
                return ChatResponse(
                    content="Your main coding project is in D:\\Projects.",
                    finish_reason="stop",
                )
            for line in (system_instruction or "").splitlines():
                if "coding project is in" in line.lower() or "project is in" in line.lower():
                    clean_info = line.strip(" -*•")
                    if clean_info.startswith("[PROJECT]"):
                        clean_info = clean_info[9:].strip()
                    if clean_info:
                        return ChatResponse(
                            content=f"Your {clean_info}.",
                            finish_reason="stop",
                        )
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="recall_memory", arguments={"query": "main coding project"})],
                finish_reason="tool_calls",
            )

        if "what do you remember about my projects" in user_lower or "what do you remember about projects" in user_lower:
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="list_memories", arguments={"category": "PROJECT"})],
                finish_reason="tool_calls",
            )

        if any(kw in user_lower for kw in ["what do you remember about me", "what do you remember", "list memories"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="list_memories", arguments={})],
                finish_reason="tool_calls",
            )

        # Phase 9: Web Search Intelligence Triggers
        if user_lower.startswith("search the web for ") or user_lower.startswith("search web for "):
            prefix = "search the web for " if user_lower.startswith("search the web for ") else "search web for "
            query = user_text[len(prefix):].strip(" .?!\"'")
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="web_search", arguments={"query": query})],
                finish_reason="tool_calls",
            )

        if "latest python documentation" in user_lower:
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="web_search", arguments={"query": "latest Python documentation"})],
                finish_reason="tool_calls",
            )

        if "information about postgresql" in user_lower or "postgresql 16" in user_lower:
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="web_search", arguments={"query": "information about PostgreSQL 16"})],
                finish_reason="tool_calls",
            )

        if "documentation for playwright" in user_lower:
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="web_search", arguments={"query": "best documentation for Playwright"})],
                finish_reason="tool_calls",
            )

        # 3. Contextual Reference Trigger (e.g. 'Search for FastAPI' after Chrome is already active)
        if user_lower.startswith("search for ") or user_lower.startswith("search "):
            prefix = "search for " if user_lower.startswith("search for ") else "search "
            query = user_text[len(prefix):].strip(" .?!\"'")
            has_chrome = (
                (system_instruction and "chrome" in system_instruction.lower())
                or any("chrome" in (m.content or "").lower() for m in messages)
            )
            return ChatResponse(
                content=f"Searching for '{query}' in {('active browser (Chrome)' if has_chrome else 'browser')}.",
                tool_calls=[ToolCall(name="browser_search", arguments={"query": query})],
                finish_reason="tool_calls",
            )

        # Contextual Follow-up: "Is that normal?" referring to CPU/RAM status
        if "is that normal" in user_lower or "is this normal" in user_lower:
            has_cpu_context = any(
                "cpu" in (m.content or "").lower() or "usage" in (m.content or "").lower()
                for m in messages
            )
            if has_cpu_context:
                return ChatResponse(
                    content="Yes, the CPU usage reported earlier is within the normal operating range for background tasks.",
                    finish_reason="stop",
                )

        # 4. User Question: Knowledge / Explanations
        if user_lower.startswith("what is python") or user_lower.startswith("explain python"):
            return ChatResponse(
                content="Python is a high-level, interpreted programming language known for readability, clear syntax, and broad application in AI, web development, and automation.",
                finish_reason="stop",
            )
        if user_lower.startswith("what is an api") or user_lower.startswith("what is api"):
            return ChatResponse(
                content="An API (Application Programming Interface) enables different software systems to communicate and exchange data securely through defined protocols.",
                finish_reason="stop",
            )
        if user_lower in ("how are you", "how are you?", "how are you doing", "how are you doing?"):
            return ChatResponse(
                content="I am operating at peak efficiency. All Windows subsystems and security monitors are active. How may I assist you?",
                finish_reason="stop",
            )

        # 5. Tool Call: System Info
        if any(kw in user_lower for kw in ["system info", "system status", "host info", "cpu usage", "ram usage"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="system_info", arguments={"category": "all", "include_python": True})],
                finish_reason="tool_calls",
            )

        # 6. Tool Call: Echo
        if user_lower.startswith("echo "):
            msg = user_text[5:].strip()
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="echo", arguments={"message": msg, "repeat": 1})],
                finish_reason="tool_calls",
            )

        # 7. Directory Navigation / Open Folder Triggers
        if any(folder_kw in user_lower for folder_kw in ["open downloads", "open the downloads", "open documents", "open the documents", "open desktop", "open project", "open my project", "open folder"]):
            # Extract folder name
            target_folder = "downloads"
            for candidate in ["downloads", "documents", "desktop", "project", "cwd"]:
                if candidate in user_lower:
                    target_folder = candidate
                    break
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="open_folder", arguments={"folder_path": target_folder})],
                finish_reason="tool_calls",
            )

        # 8. File and Folder Creation Triggers
        if user_lower.startswith("create a folder ") or user_lower.startswith("create folder "):
            prefix = "create a folder " if user_lower.startswith("create a folder ") else "create folder "
            raw_target = user_text[len(prefix):].strip(" .?!\"'")
            if raw_target.lower().startswith("called "):
                raw_target = raw_target[7:].strip(" .?!\"'")
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="create_folder", arguments={"folder_name": raw_target})],
                finish_reason="tool_calls",
            )

        if user_lower.startswith("create a file ") or user_lower.startswith("create file "):
            prefix = "create a file " if user_lower.startswith("create a file ") else "create file "
            raw_target = user_text[len(prefix):].strip(" .?!\"'")
            if raw_target.lower().startswith("called "):
                raw_target = raw_target[7:].strip(" .?!\"'")
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="create_file", arguments={"filename": raw_target})],
                finish_reason="tool_calls",
            )

        # Phase 9: Browser Automation & Web Operations
        if "open youtube" in user_lower:
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="open_website", arguments={"url": "https://www.youtube.com"})],
                finish_reason="tool_calls",
            )
        if "open the openai website" in user_lower or "open openai website" in user_lower or user_lower == "open openai":
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="open_website", arguments={"url": "https://openai.com"})],
                finish_reason="tool_calls",
            )
        if "open the first result" in user_lower or "open first result" in user_lower:
            found_url = "https://fastapi.tiangolo.com"
            for m in reversed(messages):
                txt = m.content or ""
                if "http://" in txt or "https://" in txt:
                    for word in txt.split():
                        if word.startswith("http://") or word.startswith("https://"):
                            found_url = word.strip(" '\"()[]")
                            break
                    break
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="open_website", arguments={"url": found_url})],
                finish_reason="tool_calls",
            )
        if user_lower.startswith("open website ") or user_lower.startswith("open url "):
            target_url = user_text.split(" ", 2)[2].strip(" .?!\"'")
            if not target_url.startswith("http://") and not target_url.startswith("https://"):
                target_url = f"https://{target_url}"
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="open_website", arguments={"url": target_url})],
                finish_reason="tool_calls",
            )

        # Read Webpage & Summarization triggers
        if any(kw in user_lower for kw in [
            "read this webpage and summarize it",
            "read this webpage",
            "read webpage",
            "summarize this page",
            "summarize the webpage",
            "summarize this webpage",
            "read the page",
        ]):
            url_arg = None
            for word in user_text.split():
                if word.startswith("http://") or word.startswith("https://"):
                    url_arg = word.strip(" '\"()[]")
                    break
            args = {"extract_main_text": True}
            if url_arg:
                args["url"] = url_arg
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="read_webpage", arguments=args)],
                finish_reason="tool_calls",
            )

        # Navigation History Triggers
        if any(kw in user_lower for kw in ["go back in browser", "go back", "browser back", "navigate back"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="browser_back", arguments={})],
                finish_reason="tool_calls",
            )
        if any(kw in user_lower for kw in ["go forward in browser", "go forward", "browser forward", "navigate forward"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="browser_forward", arguments={})],
                finish_reason="tool_calls",
            )
        if any(kw in user_lower for kw in ["reload the page", "reload page", "refresh page", "refresh the page", "browser reload"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="browser_reload", arguments={})],
                finish_reason="tool_calls",
            )
        if any(kw in user_lower for kw in ["what page am i on", "page info", "get page info", "current page info", "active page"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="get_page_info", arguments={})],
                finish_reason="tool_calls",
            )

        # Download File Trigger
        if "download file from " in user_lower or "download from " in user_lower or user_lower.startswith("download "):
            prefix = "download file from " if "download file from " in user_lower else ("download from " if "download from " in user_lower else "download ")
            d_url = user_text[user_lower.find(prefix) + len(prefix):].strip(" .?!\"'")
            if not d_url.startswith("http://") and not d_url.startswith("https://"):
                d_url = f"https://{d_url}"
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="download_file", arguments={"url": d_url})],
                finish_reason="tool_calls",
            )

        # Interactive Browser Elements
        if user_lower.startswith("click page element ") or user_lower.startswith("click element ") or user_lower.startswith("click button "):
            prefix = "click page element " if user_lower.startswith("click page element ") else ("click element " if user_lower.startswith("click element ") else "click button ")
            selector = user_text[len(prefix):].strip(" .?!\"'")
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="click_page_element", arguments={"selector": selector})],
                finish_reason="tool_calls",
            )
        if user_lower.startswith("fill text field ") or user_lower.startswith("fill field ") or user_lower.startswith("fill input "):
            rest = user_text.split(" ", 2)[2] if user_lower.startswith("fill text field ") else user_text.split(" ", 2)[2]
            parts = rest.split(" with ", 1)
            sel = parts[0].strip(" .?!\"'")
            val = parts[1].strip(" .?!\"'") if len(parts) > 1 else ""
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="fill_text_field", arguments={"selector": sel, "text": val})],
                finish_reason="tool_calls",
            )
        if user_lower.startswith("press browser key ") or user_lower.startswith("browser key "):
            prefix = "press browser key " if user_lower.startswith("press browser key ") else "browser key "
            key = user_text[len(prefix):].strip(" .?!\"'")
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="press_browser_key", arguments={"key": key})],
                finish_reason="tool_calls",
            )

        # 9. Tool Call: Launch App
        if user_lower.startswith("open ") or user_lower.startswith("launch "):
            app_target = user_text.split(" ", 1)[1].strip(" .?!\"'")
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="launch_app", arguments={"app_name": app_target})],
                finish_reason="tool_calls",
            )

        # 10. Process Info Triggers (e.g. 'What is using my RAM?', 'What's using my CPU?')
        if any(kw in user_lower for kw in ["what's using my ram", "what is using my ram", "top ram", "ram usage by process", "memory hog"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="process_info", arguments={"action": "top_memory", "limit": 5})],
                finish_reason="tool_calls",
            )
        if any(kw in user_lower for kw in ["what's using my cpu", "what is using my cpu", "top cpu", "cpu hog"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="process_info", arguments={"action": "top_cpu", "limit": 5})],
                finish_reason="tool_calls",
            )

        # 11. Clipboard Triggers
        if any(kw in user_lower for kw in ["read clipboard", "what's on my clipboard", "get clipboard"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="clipboard", arguments={"action": "read"})],
                finish_reason="tool_calls",
            )
        if user_lower.startswith("copy to clipboard ") or user_lower.startswith("write to clipboard "):
            prefix = "copy to clipboard " if user_lower.startswith("copy to clipboard ") else "write to clipboard "
            clip_text = user_text[len(prefix):].strip()
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="clipboard", arguments={"action": "write", "text": clip_text})],
                finish_reason="tool_calls",
            )

        # 12. Volume Control Triggers
        if any(kw in user_lower for kw in ["volume up", "turn up volume", "increase volume"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="volume_control", arguments={"action": "up", "steps": 2})],
                finish_reason="tool_calls",
            )
        if any(kw in user_lower for kw in ["volume down", "turn down volume", "decrease volume"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="volume_control", arguments={"action": "down", "steps": 2})],
                finish_reason="tool_calls",
            )
        if any(kw in user_lower for kw in ["mute volume", "mute audio", "unmute volume", "unmute audio", "toggle mute"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="volume_control", arguments={"action": "toggle_mute"})],
                finish_reason="tool_calls",
            )

        # 13. Input Control Triggers
        if user_lower.startswith("type text ") or user_lower.startswith("type "):
            prefix = "type text " if user_lower.startswith("type text ") else "type "
            to_type = user_text[len(prefix):].strip()
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="input_control", arguments={"action": "type", "text": to_type})],
                finish_reason="tool_calls",
            )
        if any(kw in user_lower for kw in ["press enter", "press hotkey"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="input_control", arguments={"action": "hotkey", "key": "enter"})],
                finish_reason="tool_calls",
            )

        # 14. Active Window Trigger
        if any(kw in user_lower for kw in ["active window", "focused window", "what window is focused", "current window"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="get_active_window", arguments={})],
                finish_reason="tool_calls",
            )

        # 8. Unsafe / Admin action triggers for safety tests
        if any(kw in user_lower for kw in ["delete root", "admin purge", "format c:"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="admin_purge", arguments={"target": "all"})],
                finish_reason="tool_calls",
            )

        # Window Management Triggers
        if any(kw in user_lower for kw in ["list windows", "show windows", "get windows"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="list_windows", arguments={"visible_only": True})],
                finish_reason="tool_calls",
            )

        if user_lower.startswith("focus window ") or user_lower.startswith("focus "):
            prefix = "focus window " if user_lower.startswith("focus window ") else "focus "
            target = user_text[len(prefix):].strip(" .?!\"'")
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="focus_window", arguments={"title": target})],
                finish_reason="tool_calls",
            )

        if user_lower.startswith("minimize window ") or user_lower.startswith("minimize "):
            prefix = "minimize window " if user_lower.startswith("minimize window ") else "minimize "
            target = user_text[len(prefix):].strip(" .?!\"'")
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="minimize_window", arguments={"title": target})],
                finish_reason="tool_calls",
            )

        if user_lower.startswith("maximize window ") or user_lower.startswith("maximize "):
            prefix = "maximize window " if user_lower.startswith("maximize window ") else "maximize "
            target = user_text[len(prefix):].strip(" .?!\"'")
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="maximize_window", arguments={"title": target})],
                finish_reason="tool_calls",
            )

        if user_lower.startswith("restore window ") or user_lower.startswith("restore "):
            prefix = "restore window " if user_lower.startswith("restore window ") else "restore "
            target = user_text[len(prefix):].strip(" .?!\"'")
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="restore_window", arguments={"title": target})],
                finish_reason="tool_calls",
            )

        if user_lower.startswith("close window ") or user_lower.startswith("close "):
            prefix = "close window " if user_lower.startswith("close window ") else "close "
            target = user_text[len(prefix):].strip(" .?!\"'")
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="close_window", arguments={"title": target})],
                finish_reason="tool_calls",
            )

        # Phase 13: Vision & Screen Understanding Triggers
        if any(kw in user_lower for kw in [
            "read this error for me",
            "read this error",
            "find the error in this screenshot",
            "find the error in this image",
            "explain this error message",
            "explain this error",
            "why is my ide showing this error",
            "read this build error",
            "analyze this error",
            "inspect error on screen",
            "what error is this",
        ]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="analyze_error_screenshot", arguments={})],
                finish_reason="tool_calls",
            )

        if any(kw in user_lower for kw in [
            "read the text on my screen",
            "read the text from this image",
            "read text from this image",
            "read this screenshot",
            "what does this screenshot say",
            "read the text on screen",
            "extract text from screen",
            "read image text",
        ]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="read_image_text", arguments={})],
                finish_reason="tool_calls",
            )

        if any(kw in user_lower for kw in [
            "what button should i click",
            "find the login button",
            "find the button",
            "detect elements on screen",
            "detect ui elements",
            "find buttons on screen",
        ]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="detect_screen_elements", arguments={})],
                finish_reason="tool_calls",
            )

        if any(kw in user_lower for kw in [
            "analyze the image in my clipboard",
            "analyze clipboard image",
            "what's the image on my clipboard",
            "read clipboard image",
            "image in my clipboard",
        ]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="analyze_clipboard_image", arguments={})],
                finish_reason="tool_calls",
            )

        if user_lower.startswith("analyze this image") or user_lower.startswith("describe this image") or "explain this chart" in user_lower or "analyze document" in user_lower or "explain this graph" in user_lower:
            img_path = None
            for token in user_text.split():
                if any(token.lower().endswith(ext) for ext in [".png", ".jpg", ".jpeg", ".webp", ".bmp"]):
                    img_path = token.strip(" '\"")
                    break
            args = {"prompt": user_text}
            if img_path:
                args["image_path"] = img_path
            else:
                args["image_path"] = "data/screenshots/sample.png"
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="analyze_image", arguments=args)],
                finish_reason="tool_calls",
            )

        if any(kw in user_lower for kw in [
            "what's wrong on my screen",
            "what is wrong on my screen",
            "analyze my screen",
            "describe what's currently visible",
            "describe what is visible",
            "what am i looking at",
            "what is happening in this application",
            "explain what is on my screen",
            "look at my screen",
        ]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="analyze_screen", arguments={"context": user_text})],
                finish_reason="tool_calls",
            )

        # Screenshot Trigger
        if any(kw in user_lower for kw in ["take screenshot", "screenshot", "capture screen", "screen capture"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="take_screenshot", arguments={})],
                finish_reason="tool_calls",
            )

        # File Search Trigger
        if (
            user_lower.startswith("find ")
            or user_lower.startswith("locate ")
            or "find my " in user_lower
            or "find files " in user_lower
            or (user_lower.startswith("search files") or user_lower.startswith("search for file"))
        ):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="file_search", arguments={"query": user_text})],
                finish_reason="tool_calls",
            )

        # Phase 14: Plugin, Skill & Media Integration Triggers
        if any(kw in user_lower for kw in ["list plugins", "show plugins", "what plugins are installed", "what skills are installed", "list skills", "show skills"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="list_plugins", arguments={})],
                finish_reason="tool_calls",
            )

        if user_lower.startswith("enable plugin ") or user_lower.startswith("enable skill "):
            prefix = "enable plugin " if user_lower.startswith("enable plugin ") else "enable skill "
            target = user_text[len(prefix):].strip(" .?!\"'")
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="enable_plugin", arguments={"plugin_id": target})],
                finish_reason="tool_calls",
            )

        if user_lower.startswith("disable plugin ") or user_lower.startswith("disable skill "):
            prefix = "disable plugin " if user_lower.startswith("disable plugin ") else "disable skill "
            target = user_text[len(prefix):].strip(" .?!\"'")
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="disable_plugin", arguments={"plugin_id": target})],
                finish_reason="tool_calls",
            )

        if any(kw in user_lower for kw in ["what's playing", "what is playing", "media status", "now playing", "current track", "what song is this"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="get_media_status", arguments={})],
                finish_reason="tool_calls",
            )

        if any(kw in user_lower for kw in ["play music", "play song", "resume music"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="control_media", arguments={"action": "play"})],
                finish_reason="tool_calls",
            )

        if any(kw in user_lower for kw in ["pause music", "pause song", "stop music"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="control_media", arguments={"action": "pause"})],
                finish_reason="tool_calls",
            )

        if any(kw in user_lower for kw in ["skip this song", "skip song", "next track", "next song"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="control_media", arguments={"action": "next"})],
                finish_reason="tool_calls",
            )

        if any(kw in user_lower for kw in ["previous track", "previous song", "prev track", "prev song"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="control_media", arguments={"action": "previous"})],
                finish_reason="tool_calls",
            )

        if any(kw in user_lower for kw in ["get system summary", "system summary", "give me system summary", "show system summary"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="get_system_summary", arguments={})],
                finish_reason="tool_calls",
            )

        if any(kw in user_lower for kw in ["create a backup", "backup my data", "backup jarvis", "take a backup", "make a backup"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="create_backup", arguments={})],
                finish_reason="tool_calls",
            )

        # Confirmation required trigger for safety tests
        if any(kw in user_lower for kw in ["restart network", "system reconfigure"]):
            return ChatResponse(
                content=None,
                tool_calls=[ToolCall(name="restart_network", arguments={"adapter": "Ethernet"})],
                finish_reason="tool_calls",
            )

        # Conversational default
        return ChatResponse(
            content=f"JARVIS: Received '{user_text}'. {self.default_reply}",
            finish_reason="stop",
        )

    def generate_stream(
        self,
        messages: list[ChatMessage],
        tools: Optional[list[dict[str, Any]]] = None,
        system_instruction: Optional[str] = None,
        **kwargs: Any,
    ) -> Iterator[ChatChunk]:
        resp = self.generate(messages=messages, tools=tools, system_instruction=system_instruction, **kwargs)
        if resp.content:
            words = resp.content.split(" ")
            for i, word in enumerate(words):
                sep = " " if i < len(words) - 1 else ""
                yield ChatChunk(content_delta=word + sep)
        if resp.tool_calls:
            yield ChatChunk(tool_calls_delta=resp.tool_calls)
        yield ChatChunk(finish_reason=resp.finish_reason)
