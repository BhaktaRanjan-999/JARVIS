"""Controlled terminal execution and strict command risk classification."""

import os
from pathlib import Path
import shlex
import subprocess
import time
from typing import Callable, Optional

from app.developer.models import CommandClassification, ExecutionResult, RiskLevel
from app.developer.secrets import SecretProtector
from app.developer.workspace import WorkspaceManager
from app.logging import get_logger

logger = get_logger("developer.terminal")


class TerminalSecurityError(PermissionError):
    """Raised when a command is rejected by terminal security policy."""
    pass


class ControlledTerminal:
    """Executes validated commands within workspace boundaries and captures structured results."""

    # Explicit SAFE commands that can be executed without modal confirmation
    SAFE_COMMAND_PREFIXES: tuple[tuple[str, ...], ...] = (
        ("git", "status"),
        ("git", "diff"),
        ("git", "log"),
        ("git", "branch"),
        ("git", "show"),
        ("git", "--version"),
        ("pytest",),
        ("npm", "test"),
        ("npm", "run", "test"),
        ("python", "-m", "unittest"),
        ("python", "-m", "pytest"),
        ("python", "--version"),
        ("python", "-V"),
        ("pip", "list"),
        ("npm", "list"),
        ("node", "--version"),
        ("npm", "--version"),
    )

    # Commands requiring interactive confirmation before execution
    CONFIRM_COMMAND_PREFIXES: tuple[tuple[str, ...], ...] = (
        ("pip", "install"),
        ("pip", "uninstall"),
        ("npm", "install"),
        ("npm", "i"),
        ("npm", "run", "build"),
        ("npm", "run", "lint"),
        ("npm", "run"),
        ("git", "commit"),
        ("git", "checkout"),
        ("git", "pull"),
        ("git", "merge"),
        ("git", "stash"),
        ("git", "add"),
        ("git", "reset"),
        ("python",),
        ("node",),
        ("npx",),
    )

    # Explicitly BLOCKED dangerous commands and patterns
    BLOCKED_EXECUTABLES: set[str] = {
        "format",
        "diskpart",
        "reg",
        "regedit",
        "net",
        "net1",
        "runas",
        "shutdown",
        "reboot",
        "bcdedit",
        "takeown",
        "icacls",
        "vssadmin",
        "wmic",
        "powershell_ise",
    }

    BLOCKED_SUBCOMMAND_PATTERNS: tuple[str, ...] = (
        "rmdir /s",
        "rmdir /q",
        "rd /s",
        "rd /q",
        "del /s",
        "del /f /q",
        "del /q /s",
        "rm -rf",
        "rm -fr",
        "rm -r",
        "drop database",
        "drop table",
        ":(){ :|:& };:",
        "invoke-expression",
        "iex",
        "downloadstring",
        "curl |",
        "wget |",
    )

    def __init__(
        self,
        workspace_manager: WorkspaceManager,
        secret_protector: Optional[SecretProtector] = None,
        custom_runner: Optional[Callable[[list[str], Path], ExecutionResult]] = None,
    ):
        self.workspace_manager = workspace_manager
        self.secret_protector = secret_protector or SecretProtector()
        self.custom_runner = custom_runner

    def classify_command(self, command_str: str) -> CommandClassification:
        """Parse command and determine its security risk tier (SAFE, CONFIRM_REQUIRED, or DANGEROUS_BLOCKED)."""
        raw = command_str.strip()
        lower_raw = raw.lower()

        # 1. Check blocked substring patterns (destructive file deletes, fork bombs, download pipes)
        for pattern in self.BLOCKED_SUBCOMMAND_PATTERNS:
            if pattern in lower_raw:
                return CommandClassification(
                    executable="blocked",
                    arguments=[],
                    risk_level=RiskLevel.DANGEROUS_BLOCKED,
                    reason=f"Command contains prohibited destructive pattern '{pattern}'",
                    raw_command=raw,
                )

        # 2. Check chained injections / unsafe shell pipeline delimiters
        # We allow simple flags, but block arbitrary chaining like 'pytest; rm -rf /' or 'git status && format C:'
        if any(token in raw for token in (";", "&&", "||", "|", "&")):
            # If chaining is used, inspect each part
            parts = [p.strip() for p in raw.replace("&&", "\n").replace("||", "\n").replace(";", "\n").replace("&", "\n").splitlines() if p.strip()]
            for p in parts:
                p_cls = self.classify_single_command(p)
                if p_cls.risk_level == RiskLevel.DANGEROUS_BLOCKED:
                    return CommandClassification(
                        executable=p_cls.executable,
                        arguments=[],
                        risk_level=RiskLevel.DANGEROUS_BLOCKED,
                        reason=f"Chained command contains dangerous subsegment: '{p}' ({p_cls.reason})",
                        raw_command=raw,
                    )
            # If all subsegments are at least safe or confirm, treat chained commands as CONFIRM_REQUIRED
            return CommandClassification(
                executable="chained",
                arguments=[],
                risk_level=RiskLevel.CONFIRM_REQUIRED,
                reason="Command uses shell chaining (&&, ||, ;, &), requiring user verification",
                raw_command=raw,
            )

        return self.classify_single_command(raw)

    def classify_single_command(self, raw: str) -> CommandClassification:
        """Classify a single unchained command."""
        try:
            tokens = shlex.split(raw, posix=False)
        except Exception:
            tokens = raw.split()

        if not tokens:
            return CommandClassification(
                executable="",
                arguments=[],
                risk_level=RiskLevel.DANGEROUS_BLOCKED,
                reason="Empty command",
                raw_command=raw,
            )

        exe = Path(tokens[0]).name.lower()
        # Strip Windows executable extensions if present
        for ext in (".exe", ".cmd", ".bat"):
            if exe.endswith(ext):
                exe = exe[:-len(ext)]
                break

        args = tokens[1:]
        lower_args = [a.lower() for a in args]

        # Check blocked executables
        if exe in self.BLOCKED_EXECUTABLES:
            return CommandClassification(
                executable=exe,
                arguments=args,
                risk_level=RiskLevel.DANGEROUS_BLOCKED,
                reason=f"Executable '{exe}' is strictly blocked for security",
                raw_command=raw,
            )

        # Special check: git push
        if exe == "git" and lower_args and lower_args[0] == "push":
            return CommandClassification(
                executable=exe,
                arguments=args,
                risk_level=RiskLevel.DANGEROUS_BLOCKED,
                reason="Direct 'git push' operations are blocked to prevent unauthorized remote changes",
                raw_command=raw,
            )

        # Check SAFE prefixes
        for safe_prefix in self.SAFE_COMMAND_PREFIXES:
            if exe == safe_prefix[0]:
                sub_len = len(safe_prefix) - 1
                if sub_len == 0 or lower_args[:sub_len] == list(safe_prefix[1:]):
                    return CommandClassification(
                        executable=exe,
                        arguments=args,
                        risk_level=RiskLevel.SAFE,
                        reason="Standard read-only or local verification command",
                        raw_command=raw,
                    )

        # Check CONFIRM prefixes
        for confirm_prefix in self.CONFIRM_COMMAND_PREFIXES:
            if exe == confirm_prefix[0]:
                sub_len = len(confirm_prefix) - 1
                if sub_len == 0 or lower_args[:sub_len] == list(confirm_prefix[1:]):
                    return CommandClassification(
                        executable=exe,
                        arguments=args,
                        risk_level=RiskLevel.CONFIRM_REQUIRED,
                        reason=f"Command modifies environment, dependencies, or repository ({exe})",
                        raw_command=raw,
                    )

        # Unrecognized command: default to CONFIRM_REQUIRED if within approved developer tools
        if exe in ("pip", "npm", "yarn", "pnpm", "python", "node", "git", "pytest", "cargo", "mvn", "gradle"):
            return CommandClassification(
                executable=exe,
                arguments=args,
                risk_level=RiskLevel.CONFIRM_REQUIRED,
                reason=f"Developer tool '{exe}' requires confirmation for non-default flags",
                raw_command=raw,
            )

        # Completely unknown executable: block by default
        return CommandClassification(
            executable=exe,
            arguments=args,
            risk_level=RiskLevel.DANGEROUS_BLOCKED,
            reason=f"Unrecognized or unapproved executable '{exe}'. Only approved development tools are permitted.",
            raw_command=raw,
        )

    def execute(self, command_str: str, timeout_seconds: float = 60.0) -> ExecutionResult:
        """Validate and execute command within active workspace directory."""
        if not self.workspace_manager.active_workspace:
            raise TerminalSecurityError("No active project workspace opened.")

        classification = self.classify_command(command_str)
        if classification.risk_level == RiskLevel.DANGEROUS_BLOCKED:
            logger.warning(
                f"Blocked dangerous command: '{command_str}'. Reason: {classification.reason}",
                event="command_blocked",
            )
            raise TerminalSecurityError(
                f"Command blocked by security policy: {classification.reason}"
            )

        cwd = self.workspace_manager.active_workspace.root_path
        start_time = time.time()

        # If custom runner provided (e.g. for unit tests)
        if self.custom_runner:
            result = self.custom_runner(shlex.split(command_str, posix=False), cwd)
            clean_stdout = self.secret_protector.redact_secrets(result.stdout)
            clean_stderr = self.secret_protector.redact_secrets(result.stderr)
            return ExecutionResult(
                success=result.success,
                exit_code=result.exit_code,
                stdout=clean_stdout,
                stderr=clean_stderr,
                duration=result.duration,
            )

        # Real process execution with bounded timeout
        try:
            # Run using Windows cmd.exe or PowerShell via subprocess
            proc = subprocess.run(
                command_str,
                cwd=str(cwd),
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
            )
            duration = round(time.time() - start_time, 3)
            clean_stdout = self.secret_protector.redact_secrets(proc.stdout)
            clean_stderr = self.secret_protector.redact_secrets(proc.stderr)

            return ExecutionResult(
                success=(proc.returncode == 0),
                exit_code=proc.returncode,
                stdout=clean_stdout,
                stderr=clean_stderr,
                duration=duration,
            )
        except subprocess.TimeoutExpired:
            duration = round(time.time() - start_time, 3)
            return ExecutionResult(
                success=False,
                exit_code=-1,
                stdout="",
                stderr=f"Command timed out after {timeout_seconds} seconds.",
                duration=duration,
            )
        except Exception as e:
            duration = round(time.time() - start_time, 3)
            return ExecutionResult(
                success=False,
                exit_code=1,
                stdout="",
                stderr=f"Execution failed: {str(e)}",
                duration=duration,
            )
