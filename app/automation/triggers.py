"""Trigger models and evaluation for the Trigger-Condition-Action automation pipeline."""

from datetime import datetime, timezone
from typing import Any, Optional
from app.automation.models import TriggerType
from app.logging import get_logger

logger = get_logger("automation.triggers")


class TriggerEvaluator:
    """Evaluates whether an automation rule trigger is satisfied."""

    @staticmethod
    def evaluate(
        trigger_type: TriggerType,
        trigger_config: dict[str, Any],
        current_dt: Optional[datetime] = None,
        last_run_at: Optional[str] = None,
        next_run_at: Optional[str] = None,
    ) -> bool:
        now = current_dt or datetime.now(timezone.utc)

        if trigger_type == TriggerType.TIME:
            # Matches when current time >= target_time and not already run
            target_str = trigger_config.get("target_time")
            if not target_str:
                return False
            try:
                target_dt = datetime.fromisoformat(target_str)
                if target_dt.tzinfo is None:
                    target_dt = target_dt.replace(tzinfo=timezone.utc)
                if now >= target_dt:
                    if last_run_at:
                        last_dt = datetime.fromisoformat(last_run_at)
                        if last_dt.tzinfo is None:
                            last_dt = last_dt.replace(tzinfo=timezone.utc)
                        if last_dt >= target_dt:
                            return False  # Already executed
                    return True
            except Exception as e:
                logger.error(f"Error evaluating TIME trigger: {e}")
            return False

        elif trigger_type == TriggerType.INTERVAL:
            # Matches every interval_seconds
            interval_sec = float(trigger_config.get("interval_seconds", 60))
            if not last_run_at:
                return True
            try:
                last_dt = datetime.fromisoformat(last_run_at)
                if last_dt.tzinfo is None:
                    last_dt = last_dt.replace(tzinfo=timezone.utc)
                return (now - last_dt).total_seconds() >= interval_sec
            except Exception as e:
                logger.error(f"Error evaluating INTERVAL trigger: {e}")
            return False

        elif trigger_type in (TriggerType.CRON, TriggerType.CUSTOM_CONDITION, TriggerType.SYSTEM_EVENT, TriggerType.APPLICATION_EVENT):
            # Check if scheduled next_run_at has arrived
            if next_run_at:
                try:
                    next_dt = datetime.fromisoformat(next_run_at)
                    if next_dt.tzinfo is None:
                        next_dt = next_dt.replace(tzinfo=timezone.utc)
                    return now >= next_dt
                except Exception:
                    pass
            # For system/application events, evaluation happens in Condition stage
            return True

        return False
