"""Extensible GitHub integration foundation interface (no external token required)."""

from typing import Any, Optional


class BaseGitHubService:
    """Abstract interface defining future GitHub integration points."""

    def get_repository_info(self, owner: str, repo: str) -> dict[str, Any]:
        raise NotImplementedError

    def list_issues(self, owner: str, repo: str, state: str = "open") -> list[dict[str, Any]]:
        raise NotImplementedError

    def list_pull_requests(self, owner: str, repo: str, state: str = "open") -> list[dict[str, Any]]:
        raise NotImplementedError

    def list_workflow_runs(self, owner: str, repo: str) -> list[dict[str, Any]]:
        raise NotImplementedError


class MockGitHubService(BaseGitHubService):
    """Local mock GitHub service for Phase 12 verification without external tokens."""

    def __init__(self, mock_data: Optional[dict[str, Any]] = None):
        self.mock_data = mock_data or {}

    def get_repository_info(self, owner: str, repo: str) -> dict[str, Any]:
        return self.mock_data.get(
            "repo",
            {
                "full_name": f"{owner}/{repo}",
                "description": "JARVIS AI Assistant Project",
                "stars": 42,
                "forks": 5,
                "default_branch": "main",
                "open_issues_count": 2,
            },
        )

    def list_issues(self, owner: str, repo: str, state: str = "open") -> list[dict[str, Any]]:
        return self.mock_data.get(
            "issues",
            [
                {"id": 101, "title": "Add developer workspace UI", "state": state, "number": 1},
                {"id": 102, "title": "Support Dockerfile parsing", "state": state, "number": 2},
            ],
        )

    def list_pull_requests(self, owner: str, repo: str, state: str = "open") -> list[dict[str, Any]]:
        return self.mock_data.get(
            "pull_requests",
            [
                {"id": 201, "title": "Phase 12 developer tools", "state": state, "number": 3, "branch": "feature/phase12"},
            ],
        )

    def list_workflow_runs(self, owner: str, repo: str) -> list[dict[str, Any]]:
        return self.mock_data.get(
            "workflows",
            [
                {"id": 301, "name": "CI Tests", "status": "completed", "conclusion": "success"},
            ],
        )
