"""Condition evaluator for automation rules."""

import os
from typing import Any, Callable, Optional
import psutil

from app.logging import get_logger

logger = get_logger("automation.conditions")


class ConditionEvaluator:
    """Evaluates predicates and environment conditions before firing an action."""

    def __init__(self, metrics_provider: Optional[Callable[[], dict[str, Any]]] = None):
        self._metrics_provider = metrics_provider

    def set_metrics_provider(self, provider: Callable[[], dict[str, Any]]) -> None:
        self._metrics_provider = provider

    def _get_metrics(self) -> dict[str, Any]:
        if self._metrics_provider:
            return self._metrics_provider()

        # Default real system metrics
        cpu = psutil.cpu_percent(interval=None)
        mem = psutil.virtual_memory().percent
        battery = psutil.sensors_battery()
        batt_percent = battery.percent if battery else None

        return {
            "cpu_percent": cpu,
            "memory_percent": mem,
            "battery_percent": batt_percent,
        }

    def evaluate(self, condition_config: dict[str, Any]) -> bool:
        """Evaluate condition configuration against current system and custom state."""
        if not condition_config:
            return True  # No conditions specified -> trivially satisfied

        metrics = self._get_metrics()

        # 1. CPU Threshold Condition
        if "cpu_above" in condition_config:
            threshold = float(condition_config["cpu_above"])
            curr_cpu = metrics.get("cpu_percent", 0.0)
            if curr_cpu < threshold:
                logger.debug(f"Condition failed: CPU {curr_cpu}% is not above {threshold}%")
                return False

        # 2. RAM Threshold Condition
        if "ram_above" in condition_config:
            threshold = float(condition_config["ram_above"])
            curr_ram = metrics.get("memory_percent", 0.0)
            if curr_ram < threshold:
                logger.debug(f"Condition failed: RAM {curr_ram}% is not above {threshold}%")
                return False

        # 3. Battery Threshold Condition
        if "battery_below" in condition_config:
            threshold = float(condition_config["battery_below"])
            curr_batt = metrics.get("battery_percent")
            if curr_batt is not None and curr_batt >= threshold:
                logger.debug(f"Condition failed: Battery {curr_batt}% is not below {threshold}%")
                return False

        # 4. Process Running Condition
        if "process_running" in condition_config:
            target_proc = condition_config["process_running"].lower()
            is_running = any(p.name().lower() == target_proc for p in psutil.process_iter(["name"]))
            if not is_running:
                logger.debug(f"Condition failed: Process '{target_proc}' is not running")
                return False

        # 5. Process NOT Running Condition (e.g. dev server offline)
        if "process_not_running" in condition_config:
            target_proc = condition_config["process_not_running"].lower()
            is_running = any(p.name().lower() == target_proc for p in psutil.process_iter(["name"]))
            if is_running:
                logger.debug(f"Condition failed: Process '{target_proc}' is unexpectedly running")
                return False

        return True
