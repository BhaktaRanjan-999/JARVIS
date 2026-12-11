"""Test runner abstraction for executing test suites and extracting structured metrics."""

from pathlib import Path
import re
from typing import Optional

from app.developer.models import ProjectType, TestResult
from app.developer.terminal import ControlledTerminal
from app.developer.workspace import WorkspaceManager
from app.logging import get_logger

logger = get_logger("developer.test_runner")


class TestRunner:
    """Detects, runs, and parses project test commands through ControlledTerminal."""

    __test__ = False

    def __init__(self, workspace_manager: WorkspaceManager, terminal: ControlledTerminal):
        self.workspace_manager = workspace_manager
        self.terminal = terminal

    def detect_test_command(self) -> str:
        """Infer the default test command based on workspace project files."""
        if not self.workspace_manager.active_workspace:
            return "pytest"

        root = self.workspace_manager.active_workspace.root_path
        ptype = self.workspace_manager.active_workspace.project_type

        if ptype in (ProjectType.NODE, ProjectType.NEXTJS) or (root / "package.json").is_file():
            return "npm test"
        elif ptype == ProjectType.JAVA or (root / "pom.xml").is_file():
            return "mvn test"
        elif (root / "build.gradle").is_file() or (root / "build.gradle.kts").is_file():
            return "gradle test"
        elif (root / "pyproject.toml").is_file() or (root / "tests").is_dir() or (root / "pytest.ini").is_file():
            return "pytest"
        else:
            return "python -m unittest"

    def run_tests(
        self,
        command_override: Optional[str] = None,
        test_path_or_args: Optional[str] = None,
    ) -> TestResult:
        """Execute test suite and parse passed, failed, and error counts."""
        base_cmd = command_override or self.detect_test_command()
        if test_path_or_args:
            full_cmd = f"{base_cmd} {test_path_or_args}"
        else:
            full_cmd = base_cmd

        exec_res = self.terminal.execute(full_cmd)
        combined_output = f"{exec_res.stdout}\n{exec_res.stderr}".strip()

        passed, failed, errors = self._parse_test_metrics(combined_output, exec_res.exit_code)

        summary_parts = []
        if passed > 0:
            summary_parts.append(f"{passed} passed")
        if failed > 0:
            summary_parts.append(f"{failed} failed")
        if errors > 0:
            summary_parts.append(f"{errors} errors")

        summary_str = ", ".join(summary_parts) if summary_parts else ("Tests Passed" if exec_res.success else "Tests Failed")
        summary = f"{summary_str} (exit code: {exec_res.exit_code}, duration: {exec_res.duration:.2f}s)"

        test_result = TestResult(
            success=exec_res.success,
            exit_code=exec_res.exit_code,
            passed=passed,
            failed=failed,
            errors=errors,
            duration=exec_res.duration,
            summary=summary,
            raw_output=combined_output,
        )

        # Record test run in repository if available
        if self.workspace_manager.repository and self.workspace_manager.active_workspace:
            self.workspace_manager.repository.record_test_run(
                workspace_id=self.workspace_manager.active_workspace.id,
                command=full_cmd,
                exit_code=exec_res.exit_code,
                passed_count=passed,
                failed_count=failed,
                error_count=errors,
                duration_seconds=exec_res.duration,
                stdout=exec_res.stdout,
                stderr=exec_res.stderr,
            )

        return test_result

    def _parse_test_metrics(self, output: str, exit_code: int) -> tuple[int, int, int]:
        """Extract passed, failed, and error counts from output logs."""
        passed = 0
        failed = 0
        errors = 0

        # 1. Pytest format: "== 2 passed, 1 failed, 1 error in 0.5s =="
        pytest_match = re.search(r"(=+\s+)?(?:(\d+)\s+passed)?(?:,\s*)?(?:(\d+)\s+failed)?(?:,\s*)?(?:(\d+)\s+errors?)?", output)
        if pytest_match:
            p = pytest_match.group(2)
            f = pytest_match.group(3)
            e = pytest_match.group(4)
            if p or f or e:
                passed = int(p) if p else 0
                failed = int(f) if f else 0
                errors = int(e) if e else 0
                return passed, failed, errors

        # 2. Unittest format: "Ran 5 tests in 0.002s\n\nOK" or "FAILED (failures=2, errors=1)"
        ran_match = re.search(r"Ran\s+(\d+)\s+tests?", output)
        if ran_match:
            total = int(ran_match.group(1))
            failures_match = re.search(r"failures=(\d+)", output)
            errors_match = re.search(r"errors=(\d+)", output)
            f_count = int(failures_match.group(1)) if failures_match else 0
            e_count = int(errors_match.group(1)) if errors_match else 0
            failed = f_count
            errors = e_count
            passed = max(0, total - (failed + errors))
            return passed, failed, errors

        # 3. Jest / Vitest format: "Tests: 1 failed, 4 passed, 5 total"
        jest_match = re.search(r"Tests:\s+(?:(\d+)\s+failed,\s*)?(?:(\d+)\s+passed,\s*)?(\d+)\s+total", output)
        if jest_match:
            f = jest_match.group(1)
            p = jest_match.group(2)
            failed = int(f) if f else 0
            passed = int(p) if p else 0
            return passed, failed, 0

        # Default fallback based on exit code
        if exit_code == 0:
            passed = 1
        else:
            failed = 1

        return passed, failed, errors
