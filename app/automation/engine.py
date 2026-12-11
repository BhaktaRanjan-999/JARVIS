"""Automation Engine coordinating Trigger-Condition-Action evaluation and execution auditing."""

from datetime import datetime, timedelta, timezone
import threading
from typing import Any, Callable, List, Optional

from app.automation.actions import ActionDispatcher
from app.automation.conditions import ConditionEvaluator
from app.automation.models import AutomationRule, TriggerType
from app.automation.triggers import TriggerEvaluator
from app.database.repositories.automations import AutomationRepository
from app.logging import get_logger

logger = get_logger("automation.engine")


class AutomationEngine:
    """Core engine evaluating automation rules, trigger criteria, conditions, and actions."""

    def __init__(
        self,
        repository: AutomationRepository,
        action_dispatcher: ActionDispatcher,
        condition_evaluator: Optional[ConditionEvaluator] = None,
    ):
        self.repository = repository
        self.action_dispatcher = action_dispatcher
        self.condition_evaluator = condition_evaluator or ConditionEvaluator()
        self._listeners: List[Callable[[AutomationRule, str], None]] = []
        self._lock = threading.Lock()

    def add_listener(self, listener: Callable[[AutomationRule, str], None]) -> None:
        with self._lock:
            if listener not in self._listeners:
                self._listeners.append(listener)

    def remove_listener(self, listener: Callable[[AutomationRule, str], None]) -> None:
        with self._lock:
            if listener in self._listeners:
                self._listeners.remove(listener)

    def create_rule(
        self,
        name: str,
        trigger_type: TriggerType,
        description: str = "",
        trigger_config: Optional[dict[str, Any]] = None,
        condition_config: Optional[dict[str, Any]] = None,
        action_config: Optional[dict[str, Any]] = None,
        cron_expression: Optional[str] = None,
        enabled: bool = True,
        next_run_at: Optional[str] = None,
    ) -> AutomationRule:
        rule_id = self.repository.create_automation(
            name=name.strip(),
            trigger_type=trigger_type.value,
            description=description.strip(),
            trigger_config=trigger_config,
            condition_config=condition_config,
            action_config=action_config,
            cron_expression=cron_expression,
            enabled=enabled,
            next_run_at=next_run_at,
        )
        d = self.repository.get_automation(rule_id)
        rule = AutomationRule(**d)
        logger.info(f"Automation rule created: '{rule.name}' (Trigger: {rule.trigger_type.value})", event="rule_created")
        self._notify_listeners(rule, "created")
        return rule

    def get_rule(self, rule_id: str) -> Optional[AutomationRule]:
        d = self.repository.get_automation(rule_id)
        return AutomationRule(**d) if d else None

    def enable_rule(self, rule_id: str, enabled: bool) -> bool:
        ok = self.repository.set_enabled(rule_id, enabled)
        rule = self.get_rule(rule_id)
        if ok and rule:
            logger.info(f"Automation rule '{rule.name}' enabled={enabled}", event="rule_toggled")
            self._notify_listeners(rule, "toggled")
        return ok

    def delete_rule(self, rule_id: str) -> bool:
        rule = self.get_rule(rule_id)
        ok = self.repository.delete_automation(rule_id)
        if ok and rule:
            logger.info(f"Automation rule '{rule.name}' deleted", event="rule_deleted")
            self._notify_listeners(rule, "deleted")
        return ok

    def list_rules(self, enabled_only: bool = False) -> List[AutomationRule]:
        raw = self.repository.list_automations(enabled_only=enabled_only)
        return [AutomationRule(**r) for r in raw]

    def evaluate_rule(
        self,
        rule: AutomationRule,
        current_dt: Optional[datetime] = None,
    ) -> Optional[str]:
        """Evaluate a single rule through the Trigger -> Condition -> Action flow."""
        if not rule.enabled:
            return None

        now = current_dt or datetime.now(timezone.utc)
        now_str = now.isoformat()

        # 1. Trigger Check
        triggered = TriggerEvaluator.evaluate(
            trigger_type=rule.trigger_type,
            trigger_config=rule.trigger_config,
            current_dt=now,
            last_run_at=rule.last_run_at,
            next_run_at=rule.next_run_at,
        )
        if not triggered:
            return None

        logger.info(f"Automation rule '{rule.name}' triggered at {now_str}", event="rule_triggered")

        # 2. Condition Check
        conditions_passed = self.condition_evaluator.evaluate(rule.condition_config)
        if not conditions_passed:
            logger.info(f"Automation rule '{rule.name}' skipped: condition not met", event="rule_condition_failed")
            self.repository.record_execution(
                automation_id=rule.id,
                triggered_at=now_str,
                completed_at=now_str,
                status="skipped",
                action_result={"reason": "conditions_not_met"},
            )
            return None

        # 3. Action Execution
        exec_status = "success"
        error_msg = None
        action_res: dict[str, Any] = {}

        try:
            action_res = self.action_dispatcher.execute_action(rule.action_config)
            if action_res.get("status") in ("error", "denied"):
                exec_status = action_res.get("status", "error")
                error_msg = action_res.get("reason") or action_res.get("error")
        except Exception as e:
            exec_status = "failed"
            error_msg = str(e)
            logger.error(f"Error executing automation action for rule '{rule.name}': {e}", exc_info=True)

        completed_str = datetime.now(timezone.utc).isoformat()
        exec_id = self.repository.record_execution(
            automation_id=rule.id,
            triggered_at=now_str,
            completed_at=completed_str,
            status=exec_status,
            action_result=action_res,
            error=error_msg,
        )

        # 4. Schedule next run if interval or recurring
        next_run_str = None
        if rule.trigger_type == TriggerType.INTERVAL:
            sec = float(rule.trigger_config.get("interval_seconds", 60))
            next_dt = now + timedelta(seconds=sec)
            next_run_str = next_dt.isoformat()

        self.repository.record_run(
            automation_id=rule.id,
            last_run_at=now_str,
            next_run_at=next_run_str,
        )

        updated = self.get_rule(rule.id)
        if updated:
            self._notify_listeners(updated, "executed")

        return exec_id

    def evaluate_active_rules(self, current_dt: Optional[datetime] = None) -> List[str]:
        """Evaluate all active rules in the system."""
        active_rules = self.list_rules(enabled_only=True)
        executed_ids = []
        for r in active_rules:
            try:
                exec_id = self.evaluate_rule(r, current_dt=current_dt)
                if exec_id:
                    executed_ids.append(exec_id)
            except Exception as e:
                logger.error(f"Error during rule evaluation for '{r.name}': {e}")
        return executed_ids

    def _notify_listeners(self, rule: AutomationRule, action: str) -> None:
        with self._lock:
            listeners = list(self._listeners)
        for listener in listeners:
            try:
                listener(rule, action)
            except Exception as e:
                logger.error(f"Error in automation listener: {e}", event="listener_error")
