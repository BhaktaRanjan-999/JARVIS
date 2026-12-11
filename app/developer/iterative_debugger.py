"""Iterative debugging workflow loop with bounded attempts and automated verification."""

from typing import Any, Callable, Optional

from app.developer.analyzer import ProjectAnalyzer
from app.developer.code_editor import CodeEditor
from app.developer.models import ErrorDiagnosis, TestResult
from app.developer.test_runner import TestRunner
from app.logging import get_logger

logger = get_logger("developer.debugger")


class IterativeDebugger:
    """Manages bounded hypothesis-and-test repair loops without runaway recursion."""

    def __init__(
        self,
        analyzer: ProjectAnalyzer,
        code_editor: CodeEditor,
        test_runner: TestRunner,
        max_attempts: int = 3,
    ):
        self.analyzer = analyzer
        self.code_editor = code_editor
        self.test_runner = test_runner
        self.max_attempts = max_attempts

    def run_debug_cycle(
        self,
        test_command: Optional[str] = None,
        patch_generator_fn: Optional[Callable[[ErrorDiagnosis, int], tuple[str, str, str]]] = None,
    ) -> dict[str, Any]:
        """Execute bounded debug loop: Run tests -> If fail, diagnose -> Patch -> Retest -> Return report."""
        attempts_log = []
        applied_patches = []

        for attempt in range(1, self.max_attempts + 1):
            logger.info(f"Starting debug attempt {attempt}/{self.max_attempts}", event="debug_attempt_start")

            # 1. Run tests
            test_res = self.test_runner.run_tests(command_override=test_command)
            if test_res.success:
                logger.info("All tests passed! Debug loop finished successfully.", event="debug_success")
                return {
                    "success": True,
                    "attempts": attempt,
                    "final_test_result": test_res,
                    "applied_patches": applied_patches,
                    "log": attempts_log,
                    "message": f"Successfully fixed issues in {attempt} attempt(s). Tests are now green.",
                }

            # 2. Diagnose failure
            diagnosis = self.analyzer.diagnose_error(test_res.raw_output)
            attempt_info = {
                "attempt": attempt,
                "test_exit_code": test_res.exit_code,
                "diagnosis": diagnosis,
            }
            attempts_log.append(attempt_info)

            # 3. If patch generator provided, apply proposed fix
            if patch_generator_fn:
                try:
                    file_path, old_snippet, new_snippet = patch_generator_fn(diagnosis, attempt)
                    patch = self.code_editor.modify_snippet(file_path, old_snippet, new_snippet)
                    applied = self.code_editor.apply_patch(patch)
                    applied_patches.append(applied)
                    attempt_info["applied_patch_id"] = applied.id
                except Exception as patch_err:
                    logger.warning(f"Patch application failed on attempt {attempt}: {patch_err}")
                    attempt_info["patch_error"] = str(patch_err)
            else:
                # Without automated generator, report the diagnosis after first check
                return {
                    "success": False,
                    "attempts": 1,
                    "final_test_result": test_res,
                    "diagnosis": diagnosis,
                    "applied_patches": [],
                    "message": "Test failed. Diagnosis identified root cause.",
                }

        return {
            "success": False,
            "attempts": self.max_attempts,
            "final_test_result": test_res,
            "applied_patches": applied_patches,
            "log": attempts_log,
            "message": f"Max attempts ({self.max_attempts}) reached without resolving all test failures.",
        }
