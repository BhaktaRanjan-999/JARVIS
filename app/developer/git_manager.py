"""Controlled Git operations and repository inspection."""

from pathlib import Path
import re
from typing import Any, Optional

from app.developer.terminal import ControlledTerminal
from app.developer.workspace import WorkspaceManager
from app.logging import get_logger

logger = get_logger("developer.git")


class GitManager:
    """Provides controlled, read-only and confirmed Git operations through ControlledTerminal."""

    def __init__(self, workspace_manager: WorkspaceManager, terminal: ControlledTerminal):
        self.workspace_manager = workspace_manager
        self.terminal = terminal

    def is_git_repository(self) -> bool:
        if not self.workspace_manager.active_workspace:
            return False
        return (self.workspace_manager.active_workspace.root_path / ".git").exists()

    def get_status(self) -> dict[str, Any]:
        """Return structured Git status: branch, untracked, modified, staged files."""
        if not self.is_git_repository():
            return {"is_git": False, "branch": None, "clean": True, "files": []}

        res = self.terminal.execute("git status --porcelain -b")
        if not res.success:
            return {"is_git": False, "error": res.stderr}

        lines = res.stdout.splitlines()
        branch = "unknown"
        clean = True
        modified_files = []
        untracked_files = []
        staged_files = []

        if lines and lines[0].startswith("## "):
            branch_line = lines[0][3:].strip()
            branch = branch_line.split("...")[0].strip()

        for line in lines[1:]:
            if not line.strip():
                continue
            clean = False
            status_code = line[:2]
            filepath = line[3:].strip()

            if "?" in status_code:
                untracked_files.append(filepath)
            elif status_code[0] in ("M", "A", "D", "R"):
                staged_files.append(filepath)
            if status_code[1] in ("M", "D"):
                modified_files.append(filepath)

        return {
            "is_git": True,
            "branch": branch,
            "clean": clean,
            "staged": staged_files,
            "modified": modified_files,
            "untracked": untracked_files,
            "summary": f"Branch: {branch} | Clean: {clean} | Modified: {len(modified_files)} | Untracked: {len(untracked_files)}",
        }

    def get_diff(self, staged: bool = False, file_path: Optional[str] = None) -> str:
        """Inspect working tree or staged diff."""
        cmd = "git diff --staged" if staged else "git diff"
        if file_path:
            cmd += f" -- {file_path}"
        res = self.terminal.execute(cmd)
        return res.stdout if res.success else f"Error retrieving diff: {res.stderr}"

    def get_log(self, max_commits: int = 10) -> list[dict[str, str]]:
        """Return list of recent commits with hash, author, date, and message."""
        cmd = f"git log -n {max_commits} --pretty=format:%h|%an|%ad|%s --date=short"
        res = self.terminal.execute(cmd)
        if not res.success:
            return []

        commits = []
        for line in res.stdout.splitlines():
            parts = line.strip().split("|", 3)
            if len(parts) == 4:
                commits.append({
                    "commit_hash": parts[0],
                    "author": parts[1],
                    "date": parts[2],
                    "message": parts[3],
                })
        return commits

    def get_branches(self) -> dict[str, Any]:
        """List local branches and identify current branch."""
        res = self.terminal.execute("git branch")
        if not res.success:
            return {"branches": [], "current": None}

        branches = []
        current = None
        for line in res.stdout.splitlines():
            line_str = line.strip()
            if line_str.startswith("* "):
                name = line_str[2:].strip()
                current = name
                branches.append(name)
            elif line_str:
                branches.append(line_str)

        return {"branches": branches, "current": current}

    def commit(self, message: str, stage_all: bool = False) -> dict[str, Any]:
        """Stage files and commit with message (CONFIRM_REQUIRED)."""
        if stage_all:
            self.terminal.execute("git add -A")
        # Escape quotes in message
        safe_msg = message.replace('"', '\\"')
        res = self.terminal.execute(f'git commit -m "{safe_msg}"')
        return {
            "success": res.success,
            "stdout": res.stdout,
            "stderr": res.stderr,
        }

    def checkout(self, target: str) -> dict[str, Any]:
        """Checkout branch or file (CONFIRM_REQUIRED)."""
        res = self.terminal.execute(f"git checkout {target}")
        return {
            "success": res.success,
            "stdout": res.stdout,
            "stderr": res.stderr,
        }

    def pull(self) -> dict[str, Any]:
        """Pull latest changes from remote (CONFIRM_REQUIRED)."""
        res = self.terminal.execute("git pull")
        return {
            "success": res.success,
            "stdout": res.stdout,
            "stderr": res.stderr,
        }
