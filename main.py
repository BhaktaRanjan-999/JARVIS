"""JARVIS - Production-Quality Modular Windows Desktop AI Assistant.

Main entry point. Coordinates CLI flags, application lifecycle startup,
background system tray execution, and graceful termination.
"""

import argparse
import sys
import time

from app.core.windows_compat import configure_windows_dll_search

# Configure Windows DLL environment and preload System32 ICU before any Qt modules load
configure_windows_dll_search()

from app.config.loader import get_settings
from app.core.lifecycle import ApplicationLifecycle, LifecycleState
from app.logging import get_logger
from app.system.diagnostics import DiagnosticsManager, HealthStatus

logger = get_logger("main")


def setup_exception_handler() -> None:
    """Install global unhandled exception hook to prevent silent process crashes."""
    def handle_unhandled_exception(exc_type, exc_value, exc_traceback):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
            return
        logger.critical(
            "Unhandled critical exception in JARVIS host process",
            event="unhandled_crash",
            exc_info=(exc_type, exc_value, exc_traceback),
        )
        print(f"\n[CRITICAL ERROR] An unexpected error occurred: {exc_value}")
        print("Detailed diagnostics have been written to data/logs/jarvis.log.")

    sys.excepthook = handle_unhandled_exception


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
    """Execute startup checks in headless mode and print structured diagnostic report."""
    success = lifecycle.initialize(headless=True)
    diag_mgr = DiagnosticsManager(lifecycle)
    report = diag_mgr.run_diagnostics()

    print("\n" + report.to_text())

    tools = lifecycle.container.tool_registry.list_tools()
    print(f"\nRegistered Tools ({len(tools)}):")
    for tool in tools:
        print(f"  - {tool.name:<24} [{tool.required_permission.name:<16}] {tool.description}")

    lifecycle.shutdown()
    print("\nDiagnostics complete.")
    print("=" * 68)
    return 0 if (success and report.overall_status != HealthStatus.FAIL) else 1


def main() -> int:
    """Application entry point."""
    setup_exception_handler()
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

    if not args.headless:
        err_msg = lifecycle.service_statuses.get("ui", "UI application failed to initialize.")
        logger.critical(f"JARVIS desktop GUI failed to start: {err_msg}", event="gui_startup_failed")
        print(f"\n[JARVIS CRITICAL] Desktop GUI failed to initialize: {err_msg}")
        lifecycle.shutdown()
        return 1

    lifecycle.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
