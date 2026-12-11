"""GitHub integration models and provider abstraction."""

from typing import Any, Optional
from pydantic import BaseModel, Field
from app.integrations.base import BaseIntegrationProvider, IntegrationStatus
from app.logging import get_logger

logger = get_logger("integrations.github")


class GitHubIssue(BaseModel):
    id: int
    number: int
    title: str
    body: str = ""
    state: str = "open"
    author: str = "user"
    labels: list[str] = Field(default_factory=list)


class GitHubPullRequest(BaseModel):
    id: int
    number: int
    title: str
    state: str = "open"
    source_branch: str
    target_branch: str
    author: str = "user"


class GitHubProvider(BaseIntegrationProvider):
    """Provider-independent GitHub cloud integration adapter."""

    def __init__(self, token: Optional[str] = None):
        self._token = token
        self._mock_issues: list[GitHubIssue] = [
            GitHubIssue(id=101, number=1, title="Refactor authentication middleware", body="Improve JWT parsing", state="open", author="alice"),
            GitHubIssue(id=102, number=2, title="Fix high DPI rendering in Qt window", body="Elements scale poorly on 4K", state="open", author="bob"),
        ]
        self._mock_prs: list[GitHubPullRequest] = [
            GitHubPullRequest(id=201, number=5, title="Feature: Add plugin sandbox", state="open", source_branch="feature/plugins", target_branch="main", author="jarvis-dev"),
        ]

    @property
    def name(self) -> str:
        return "github"

    @property
    def service_type(self) -> str:
        return "vcs_cloud"

    def is_available(self) -> bool:
        return True

    def get_status(self) -> IntegrationStatus:
        return IntegrationStatus(
            name=self.name,
            service_type=self.service_type,
            is_available=True,
            is_authenticated=bool(self._token),
            details="GitHub Integration Ready",
        )

    def list_issues(self, repo: str, state: str = "open") -> list[GitHubIssue]:
        return [i for i in self._mock_issues if state == "all" or i.state == state]

    def list_pull_requests(self, repo: str) -> list[GitHubPullRequest]:
        return self._mock_prs

    def create_issue(self, repo: str, title: str, body: str = "") -> GitHubIssue:
        new_num = len(self._mock_issues) + 1
        issue = GitHubIssue(id=100 + new_num, number=new_num, title=title, body=body, state="open", author="current_user")
        self._mock_issues.append(issue)
        logger.info(f"Created issue #{issue.number} on {repo}: '{title}'", event="github_issue_created")
        return issue
