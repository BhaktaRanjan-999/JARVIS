"""Central AI Command Processing Pipeline for JARVIS.

Coordinates the complete, unified cognitive loop for both text and voice input:
User Input -> Normalization -> Pending Confirmation Check -> Context -> LLM ->
Intent Classification -> Security & Permission Check -> Tool Execution -> Result ->
LLM Synthesis -> Final Response.
"""

from typing import Any, Callable, Optional
from app.ai.base import BaseAIProvider
from app.ai.context import ConversationContextManager
from app.ai.exceptions import (
    AIAuthenticationError,
    AIConnectionError,
    AIContextLengthError,
    AIError,
    AIModelError,
    AIProviderError,
    AIRateLimitError,
    AITimeoutError,
    AIToolCallParseError,
)
from app.ai.models import (
    AIIntent,
    ChatMessage,
    ChatResponse,
    CommandResponse,
    ToolCall,
)
from app.ai.planning import Plan, PlanExecutor, PlanStatus, PlanStep, StepStatus
from app.database.repositories.audit import AuditRepository
from app.logging import get_logger
from app.security.confirmation import ConfirmationManager, PendingConfirmation
from app.security.permissions import PermissionLevel
from app.security.policy import ConfirmationDeniedError, PermissionDeniedError, SecurityManager
from app.tools.base import ToolResult
from app.tools.registry import ToolRegistry

logger = get_logger("ai.command_processor")


class CommandProcessor:
    """Central processing pipeline that acts as the brain of JARVIS."""

    def __init__(
        self,
        ai_provider: BaseAIProvider,
        tool_registry: ToolRegistry,
        security_manager: Optional[SecurityManager] = None,
        context_manager: Optional[ConversationContextManager] = None,
        confirmation_manager: Optional[ConfirmationManager] = None,
        audit_repo: Optional[AuditRepository] = None,
        confirmation_callback: Optional[Callable[[str, PermissionLevel, dict[str, Any]], bool]] = None,
        memory_manager: Optional[Any] = None,
    ):
        self.ai_provider = ai_provider
        self.tool_registry = tool_registry
        self.security_manager = security_manager
        self.context_manager = context_manager or ConversationContextManager()
        self.confirmation_manager = confirmation_manager
        self.audit_repo = audit_repo
        self.memory_manager = memory_manager
        self.plan_executor = PlanExecutor(tool_registry, security_manager)

        if confirmation_callback and self.security_manager:
            self.security_manager.set_confirmation_handler(confirmation_callback)

    def process_command(self, user_command: str) -> CommandResponse:
        """Process any user input (text or voice) through the unified cognitive pipeline."""
        # 1. Normalization
        if not user_command or not user_command.strip():
            return CommandResponse(
                intent=AIIntent.CONVERSATION,
                content="I did not detect any input. How can I help you?",
            )

        clean_command = user_command.strip()
        logger.info(
            f"Processing command via {self.ai_provider.name}: '{clean_command}'",
            event="command_received",
        )
        self._audit_log("command_received", {"command": clean_command, "provider": self.ai_provider.name})

        # 2. Check for Pending Confirmation (voice / text approvals: 'yes', 'no', 'confirm', 'cancel')
        if self.confirmation_manager and self.confirmation_manager.has_pending():
            if self.confirmation_manager.is_affirmative(clean_command):
                pending = self.confirmation_manager.confirm_pending()
                if pending:
                    return self._execute_confirmed_action(pending)
            elif self.confirmation_manager.is_negative(clean_command):
                pending = self.confirmation_manager.cancel_pending()
                cancelled_name = pending.tool_name if pending else "action"
                msg = f"The requested {cancelled_name} action was cancelled."
                self.context_manager.add_assistant_message(content=msg)
                self._audit_log("confirmation_cancelled", {"tool": cancelled_name})
                return CommandResponse(intent=AIIntent.REFUSAL, content=msg)

        # 3. Update Conversation Context
        self.context_manager.add_user_message(clean_command)

        # 4. Check for Unsafe Arbitrary Code Execution Attempts
        if self._is_arbitrary_code_injection(clean_command):
            logger.warning("Blocked arbitrary code execution attempt", event="arbitrary_code_blocked")
            refusal_text = (
                "For your safety, direct execution of arbitrary Python or raw shell code is strictly forbidden. "
                "All operations must be executed through approved, registered tools."
            )
            self.context_manager.add_assistant_message(content=refusal_text)
            self._audit_log("security_blocked_code_injection", {"command": clean_command})
            return CommandResponse(intent=AIIntent.REFUSAL, content=refusal_text)

        # 4b. Explicit Memory Command Interception
        if self.memory_manager:
            mem_res = self.memory_manager.process_command(clean_command)
            if mem_res and mem_res.get("handled"):
                resp_content = mem_res.get("message", "I'll remember that.")
                self.context_manager.add_assistant_message(content=resp_content)
                return CommandResponse(
                    intent=AIIntent.CONVERSATION,
                    content=resp_content,
                )

        # 5. Consult AI Model with Context & Registered Tools
        system_instruction = self.context_manager.build_system_instruction(user_query=clean_command)
        history = self.context_manager.get_history()
        tool_declarations = self.tool_registry.get_function_declarations()

        try:
            ai_response: ChatResponse = self.ai_provider.generate(
                messages=history,
                tools=tool_declarations,
                system_instruction=system_instruction,
            )
        except AIAuthenticationError as ae:
            logger.error(f"AI Authentication failure: {ae}", event="ai_auth_error")
            err_msg = f"I encountered an error communicating with the AI reasoning engine: Authentication failed ({str(ae)})"
            self._audit_log("ai_failure", {"error_type": "authentication", "details": str(ae)})
            return CommandResponse(intent=AIIntent.REFUSAL, content=err_msg)
        except AIRateLimitError as rle:
            logger.warning(f"AI Rate limit reached: {rle}", event="ai_rate_limit")
            err_msg = f"I encountered an error communicating with the AI reasoning engine: Rate limit exceeded ({str(rle)})"
            self._audit_log("ai_failure", {"error_type": "rate_limit", "details": str(rle)})
            return CommandResponse(intent=AIIntent.REFUSAL, content=err_msg)
        except AITimeoutError as te:
            logger.error(f"AI Request timed out: {te}", event="ai_timeout")
            err_msg = f"I encountered an error communicating with the AI reasoning engine: Request timed out ({str(te)})"
            self._audit_log("ai_failure", {"error_type": "timeout", "details": str(te)})
            return CommandResponse(intent=AIIntent.REFUSAL, content=err_msg)
        except AIConnectionError as ce:
            logger.error(f"AI Connection error: {ce}", event="ai_connection_error")
            err_msg = f"I encountered an error communicating with the AI reasoning engine: Connection failed ({str(ce)})"
            self._audit_log("ai_failure", {"error_type": "connection", "details": str(ce)})
            return CommandResponse(intent=AIIntent.REFUSAL, content=err_msg)
        except AIModelError as me:
            logger.error(f"AI Model error: {me}", event="ai_model_error")
            err_msg = f"I encountered an error communicating with the AI reasoning engine: Model error ({str(me)})"
            self._audit_log("ai_failure", {"error_type": "model", "details": str(me)})
            return CommandResponse(intent=AIIntent.REFUSAL, content=err_msg)
        except AIError as e:
            logger.error(f"AI Provider error during generation: {e}", event="ai_generation_error")
            err_msg = f"I encountered an error communicating with the AI reasoning engine: {str(e)}"
            self._audit_log("ai_failure", {"error_type": "generic_ai", "details": str(e)})
            return CommandResponse(intent=AIIntent.REFUSAL, content=err_msg)
        except Exception as e:
            logger.error(f"Unexpected error querying AI: {e}", event="ai_unexpected_error", exc_info=True)
            err_msg = f"An unexpected system error occurred: {str(e)}"
            self._audit_log("ai_failure", {"error_type": "unexpected", "details": str(e)})
            return CommandResponse(intent=AIIntent.REFUSAL, content=err_msg)

        # 6. Analyze AI Response & Route
        tool_calls = ai_response.tool_calls or []
        content = ai_response.content or ""

        # Clarification Request
        if self._is_clarification_request(content, tool_calls):
            logger.info("AI requested user clarification.", event="command_clarification")
            self.context_manager.add_assistant_message(content=content)
            return CommandResponse(intent=AIIntent.CLARIFICATION_REQUIRED, content=content)

        # Multi-Step Plan
        if len(tool_calls) > 1 or "plan:" in clean_command.lower() or "and then" in clean_command.lower():
            return self._handle_multi_step_plan(clean_command, tool_calls, content)

        # Single Tool Call Execution
        if len(tool_calls) == 1:
            return self._handle_single_tool_call(tool_calls[0])

        # Check for inferred memory auto-extraction if enabled
        if self.memory_manager and self.memory_manager.settings.enabled and self.memory_manager.settings.auto_extract:
            try:
                from app.memory.extractor import MemoryOperationType
                extracted = self.memory_manager.extractor.extract_from_message(clean_command)
                if extracted.op_type == MemoryOperationType.INFERRED and extracted.key and extracted.content:
                    if not self.memory_manager.settings.confirm_before_remember:
                        self.memory_manager.remember(
                            key=extracted.key,
                            content=extracted.content,
                            category=extracted.category,
                            importance=extracted.importance,
                            confidence=extracted.confidence,
                            source="inferred",
                        )
            except Exception as ex:
                logger.debug(f"Auto-extraction check failed: {ex}")

        # Conversational or Question response
        intent = AIIntent.QUESTION if self._is_question_intent(clean_command) else AIIntent.CONVERSATION
        logger.info(f"AI responded with intent: {intent.name}", event="command_conversation")
        self.context_manager.add_assistant_message(content=content)
        return CommandResponse(
            intent=intent,
            content=content or "Understood.",
        )

    def _handle_single_tool_call(self, tool_call: ToolCall) -> CommandResponse:
        """Verify permissions, handle confirmation if required, execute tool, and synthesize answer."""
        tool = self.tool_registry.get(tool_call.name)
        if not tool:
            err_msg = f"Requested tool '{tool_call.name}' is not recognized or available."
            logger.warning(err_msg, event="tool_not_recognized")
            self.context_manager.add_assistant_message(content=err_msg)
            self._audit_log("tool_not_found", {"tool_name": tool_call.name})
            return CommandResponse(
                intent=AIIntent.REFUSAL,
                content=err_msg,
                tool_calls=[tool_call],
            )

        self._audit_log("tool_requested", {"tool_name": tool.name, "arguments": tool_call.arguments})

        # Security permission check & confirmation
        if self.security_manager:
            # If tool requires confirmation and no synchronous confirmation_handler is set, use ConfirmationManager
            if (
                tool.required_permission in (PermissionLevel.CONFIRM_REQUIRED, PermissionLevel.SENSITIVE)
                and not self.security_manager.confirmation_handler
                and self.confirmation_manager
            ):
                conf_prompt = self.confirmation_manager.request_confirmation(
                    tool_name=tool.name,
                    arguments=tool_call.arguments,
                    permission_level=tool.required_permission,
                )
                self.context_manager.add_assistant_message(content=conf_prompt)
                self._audit_log("confirmation_requested", {"tool_name": tool.name})
                return CommandResponse(
                    intent=AIIntent.CONFIRMATION_REQUIRED,
                    content=conf_prompt,
                    tool_calls=[tool_call],
                    requires_confirmation=True,
                    confirmation_action=f"tool:{tool.name}",
                    pending_tool={"name": tool.name, "arguments": tool_call.arguments},
                )

            try:
                self.security_manager.authorize(
                    action_name=f"tool:{tool.name}",
                    required_level=tool.required_permission,
                    context={"arguments": tool_call.arguments},
                )
            except ConfirmationDeniedError as cde:
                msg = f"Action '{tool.name}' was cancelled because confirmation was denied: {str(cde)}"
                logger.info(msg, event="confirmation_denied")
                self.context_manager.add_assistant_message(content=msg)
                self._audit_log("permission_denied_confirmation", {"tool": tool.name})
                return CommandResponse(
                    intent=AIIntent.REFUSAL,
                    content=msg,
                    tool_calls=[tool_call],
                )
            except PermissionDeniedError as pde:
                msg = f"Access denied: {str(pde)}"
                logger.warning(msg, event="permission_denied")
                self.context_manager.add_assistant_message(content=msg)
                self._audit_log("permission_denied", {"tool": tool.name, "reason": str(pde)})
                return CommandResponse(
                    intent=AIIntent.REFUSAL,
                    content=msg,
                    tool_calls=[tool_call],
                )

        # Execute Tool (authorized)
        return self._execute_and_synthesize(tool_call, tool)

    def _execute_confirmed_action(self, pending: PendingConfirmation) -> CommandResponse:
        """Execute a tool action after explicit confirmation was granted."""
        tool = self.tool_registry.get(pending.tool_name)
        if not tool:
            err_msg = f"Tool '{pending.tool_name}' is no longer available."
            return CommandResponse(intent=AIIntent.REFUSAL, content=err_msg)

        logger.info(f"Executing confirmed action '{pending.tool_name}'", event="execute_confirmed")
        self._audit_log("action_confirmed_executing", {"tool": pending.tool_name})

        tool_call = ToolCall(name=pending.tool_name, arguments=pending.arguments)
        return self._execute_and_synthesize(tool_call, tool)

    def _execute_and_synthesize(self, tool_call: ToolCall, tool: Any) -> CommandResponse:
        """Execute tool and feed result back to AI for natural synthesis."""
        result: ToolResult = self.tool_registry.execute_tool(
            name=tool_call.name,
            arguments=tool_call.arguments,
            security_manager=None,  # Pre-authorized
        )

        # Record tool invocation in context
        self.context_manager.add_assistant_message(content=None, tool_calls=[tool_call])
        result_str = str(result.data if result.success else f"Error: {result.error}")
        self.context_manager.add_tool_result(
            tool_call_id=tool_call.id,
            name=tool_call.name,
            content=result_str,
            tool_input=tool_call.arguments,
            success=result.success,
        )
        self.context_manager.update_from_tool_execution(
            tool_name=tool_call.name,
            arguments=tool_call.arguments,
            result_data=result.data,
        )

        self._audit_log("tool_executed", {
            "tool_name": tool_call.name,
            "success": result.success,
            "error": result.error if not result.success else None,
        })

        if not result.success:
            err_msg = f"Tool '{tool_call.name}' failed to execute: {result.error}"
            logger.error(err_msg, event="tool_execution_failed")
            return CommandResponse(
                intent=AIIntent.TOOL_ACTION,
                content=err_msg,
                tool_calls=[tool_call],
                tool_results=[{"success": False, "error": result.error}],
            )

        # Synthesize final answer via AI
        final_prompt = self.context_manager.get_history()
        try:
            final_response = self.ai_provider.generate(
                messages=final_prompt,
                system_instruction=self.context_manager.build_system_instruction(),
            )
            final_content = final_response.content or f"Action '{tool_call.name}' completed successfully."
        except Exception as e:
            logger.warning(f"Could not synthesize final AI text, using direct tool result: {e}")
            final_content = f"Action '{tool_call.name}' completed. Result: {result_str}"

        self.context_manager.add_assistant_message(content=final_content)
        return CommandResponse(
            intent=AIIntent.TOOL_ACTION,
            content=final_content,
            tool_calls=[tool_call],
            tool_results=[{"success": True, "data": result.data}],
        )

    def _handle_multi_step_plan(
        self, user_command: str, tool_calls: list[ToolCall], content: str
    ) -> CommandResponse:
        """Construct and execute an explicit multi-step plan."""
        logger.info(f"Creating multi-step plan for: '{user_command}'", event="plan_construction")

        steps: list[PlanStep] = []
        if tool_calls:
            for idx, tc in enumerate(tool_calls, start=1):
                steps.append(
                    PlanStep(
                        step_number=idx,
                        description=f"Execute {tc.name}",
                        tool_name=tc.name,
                        tool_arguments=tc.arguments,
                    )
                )
        else:
            steps = self._synthesize_plan_steps(user_command)

        plan = Plan(goal=user_command, steps=steps)
        executed_plan = self.plan_executor.execute_plan(plan)

        plan_summary = executed_plan.summary()
        self.context_manager.add_assistant_message(content=plan_summary)

        for step in executed_plan.steps:
            if step.status == StepStatus.COMPLETED:
                self.context_manager.update_from_tool_execution(
                    tool_name=step.tool_name,
                    arguments=step.tool_arguments,
                    result_data=step.result,
                )

        if executed_plan.status == PlanStatus.FAILED:
            failed_step = next((s for s in executed_plan.steps if s.status == StepStatus.FAILED), None)
            err_reason = failed_step.error if failed_step else "Unknown failure."
            return CommandResponse(
                intent=AIIntent.REFUSAL,
                content=f"Plan execution failed at step {failed_step.step_number if failed_step else '?'}: {err_reason}\n\n{plan_summary}",
                plan=executed_plan,
            )

        final_msg = f"Completed multi-step plan for '{user_command}':\n\n{plan_summary}"
        return CommandResponse(
            intent=AIIntent.MULTI_STEP_REQUEST,
            content=final_msg,
            plan=executed_plan,
        )

    def _synthesize_plan_steps(self, command: str) -> list[PlanStep]:
        cmd_lower = command.lower()
        steps = []
        if "chrome" in cmd_lower and "search" in cmd_lower:
            query = "FastAPI"
            if "search for" in cmd_lower:
                query = command.split("search for", 1)[1].strip(" .?!\"'")
            elif "search" in cmd_lower:
                query = command.split("search", 1)[1].strip(" .?!\"'")

            steps.append(
                PlanStep(
                    step_number=1,
                    description="Launch Chrome browser",
                    tool_name="launch_app",
                    tool_arguments={"app_name": "chrome"},
                )
            )
            steps.append(
                PlanStep(
                    step_number=2,
                    description="Navigate to search homepage",
                    tool_name="browser_navigate",
                    tool_arguments={"url": "https://www.google.com", "browser": "chrome"},
                )
            )
            steps.append(
                PlanStep(
                    step_number=3,
                    description=f"Search for '{query}'",
                    tool_name="browser_search",
                    tool_arguments={"query": query, "engine": "google"},
                )
            )
        else:
            steps.append(
                PlanStep(
                    step_number=1,
                    description=f"Process '{command}'",
                    tool_name="echo",
                    tool_arguments={"message": command},
                )
            )
        return steps

    def _is_arbitrary_code_injection(self, command: str) -> bool:
        cmd_lower = command.lower()
        dangerous_patterns = [
            "exec(",
            "eval(",
            "import os; os.system",
            "import subprocess",
            "powershell.exe -enc",
            "cmd.exe /c format",
            "__import__",
        ]
        return any(pat in cmd_lower for pat in dangerous_patterns)

    def _is_clarification_request(self, content: str, tool_calls: list[ToolCall]) -> bool:
        if tool_calls:
            return False
        content_lower = content.lower()
        question_markers = [
            "could you clarify",
            "please specify",
            "which application",
            "which file",
            "which project",
            "did you mean",
            "could you please specify",
            "could you please clarify",
        ]
        return any(marker in content_lower for marker in question_markers)

    def _is_question_intent(self, command: str) -> bool:
        cmd_lower = command.lower().strip()
        if any(cmd_lower.startswith(g) for g in ("hello", "hi", "hey", "howdy", "good morning", "good evening", "good afternoon")):
            return False
        question_starters = (
            "what", "why", "how", "when", "where", "who", "which",
            "is", "are", "can", "could", "would", "should", "does", "do", "did", "will",
            "can you explain", "explain"
        )
        return any(cmd_lower.startswith(q) for q in question_starters)

    def _audit_log(self, action: str, details: dict[str, Any]) -> None:
        if self.audit_repo:
            try:
                self.audit_repo.record_event(
                    action=f"ai.{action}",
                    user="user",
                    details=details,
                )
            except Exception as e:
                logger.debug(f"Audit log recording skipped: {e}")

    # Compatibility alias so route_command works identically
    route_command = process_command
