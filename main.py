"""JARVIS - Production-Quality Modular Windows Desktop AI Assistant.

Main entry point. Coordinates CLI flags, application lifecycle startup,
background system tray execution, and graceful termination.
"""

import argparse
import sys
import time

from app.config.loader import get_settings
from app.core.lifecycle import ApplicationLifecycle, LifecycleState
from app.logging import get_logger

logger = get_logger("main")


def parse_arguments() -> argparse.Namespace:
    """Parse command-line arguments for JARVIS."""
    parser = argparse.ArgumentParser(
        prog="jarvis",
        description="JARVIS: Modular Windows Desktop AI Assistant",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run core services in background headless mode without PySide6 UI/tray",
    )
    parser.add_argument(
        "--show",
        action="store_true",
        help="Launch with main desktop window visible immediately (overrides start_minimized)",
    )
    parser.add_argument(
        "--minimized",
        action="store_true",
        help="Launch directly into background system tray (overrides show)",
    )
    parser.add_argument(
        "--diagnostics",
        action="store_true",
        help="Run self-test diagnostics, print system readiness report, and exit",
    )
    return parser.parse_args()


def run_diagnostics(lifecycle: ApplicationLifecycle) -> int:
    """Execute startup checks in headless mode and print a diagnostic report."""
    print("=" * 60)
    print(" JARVIS SELF-DIAGNOSTIC & READINESS CHECK")
    print("=" * 60)

    success = lifecycle.initialize(headless=True)

    print(f"\nOverall Lifecycle State: {lifecycle.state.name}")
    print("-" * 60)
    for service, status in lifecycle.service_statuses.items():
        print(f"  [{status:<12}] {service.upper()}")
    print("-" * 60)

    tools = lifecycle.container.tool_registry.list_tools()
    print(f"\nRegistered Tools ({len(tools)}):")
    for tool in tools:
        print(f"  - {tool.name:<18} [{tool.required_permission.name:<14}] {tool.description}")

    lifecycle.shutdown()
    print("\nDiagnostics complete.")
    print("=" * 60)
    return 0 if success else 1


def main() -> int:
    """Application entry point."""
    args = parse_arguments()
    settings = get_settings()

    if args.show:
        settings.app.start_minimized = False
    elif args.minimized:
        settings.app.start_minimized = True

    lifecycle = ApplicationLifecycle(settings)

    # 1. Diagnostics mode
    if args.diagnostics:
        return run_diagnostics(lifecycle)

    # 2. Headless background service mode
    if args.headless:
        print("[JARVIS] Launching in headless background mode (Press Ctrl+C to exit)...")
        success = lifecycle.initialize(headless=True)
        if not success:
            return 1
        try:
            while lifecycle.state == LifecycleState.READY:
                time.sleep(0.5)
        except KeyboardInterrupt:
            print("\n[JARVIS] Received shutdown signal.")
        finally:
            lifecycle.shutdown()
        return 0

    # 3. Standard Windows desktop mode with PySide6 & System Tray
    success = lifecycle.initialize(headless=False)

    # If this was a secondary instance, exit cleanly
    if lifecycle.is_duplicate_instance:
        print("[JARVIS] Existing instance is already running. Brought running window to foreground.")
        return 0

    if not success:
        print("[JARVIS] Failed to initialize lifecycle services.")
        return 1

    ui_app = lifecycle.container.ui_app
    if ui_app:
        # Check if any services had non-fatal startup warnings and notify
        for svc, stat in lifecycle.service_statuses.items():
            if "DEGRADED" in stat or "FAILED" in stat:
                ui_app.notify_startup_error(svc.upper(), stat)

        exit_code = ui_app.exec()
        lifecycle.shutdown()
        return exit_code

    lifecycle.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
