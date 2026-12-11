"""Comprehensive test suite for JARVIS Developer & Coding Agent Subsystem (Phase 12).

Verifies:
1. Project detection (Python, Node, FastAPI, Java).
2. Workspace restrictions (outside path containment).
3. File filtering (ignored dirs: .git, node_modules, venv, build dirs).
4. Code search (regex, line numbers, context before/after).
5. Project indexing (source, test, config, doc, dependency categories).
6. Secret-file filtering (.env, *.key, credentials.* blocked).
7. Command classification (SAFE, CONFIRM_REQUIRED, DANGEROUS_BLOCKED).
8. Command blocking (destructive commands blocked by policy).
9. Safe command execution (stdout, exit code, execution time).
10. Permission enforcement (SecurityManager authorization).
11. Terminal output capture (structured result, secret redaction).
12. Code patch generation (unified diff preview).
13. Diff preview (diff generated without modifying disk).
14. Patch rejection and revert (rollback to original backup).
15. Test runner (detection, test metrics parsing).
16. Git status (branch, modified, untracked, staged).
17. Git diff (staged and unstaged inspection).
18. Error analysis (traceback parsing, source location, suggested fix).
19. Context selection (line bounding and chunking).
20. Workspace path security (traversal attacks, forbidden Windows roots).
"""

import os
from pathlib import Path
import tempfile
import pytest

from app.config.settings import DatabaseSettings, SecuritySettings
from app.database.connection import DatabaseManager
from app.database.repositories.audit import AuditRepository
from app.database.repositories.workspaces import WorkspaceRepository
from app.database.schema import initialize_database_schema
from app.developer.analyzer import ProjectAnalyzer
from app.developer.code_editor import CodeEditor
from app.developer.code_reader import CodeReader
from app.developer.detector import ProjectDetector
from app.developer.git_manager import GitManager
from app.developer.indexer import ProjectIndexer
from app.developer.models import ExecutionResult, ProjectType, RiskLevel
from app.developer.secrets import SecretProtector
from app.developer.terminal import ControlledTerminal, TerminalSecurityError
from app.developer.test_runner import TestRunner
from app.developer.workspace import WorkspaceManager, WorkspaceSecurityError
from app.security.permissions import PermissionLevel
from app.security.policy import SecurityManager
from app.tools.builtin.developer_tools import (
    AnalyzeProjectTool,
    ApplyCodeEditTool,
    DiagnoseErrorTool,
    FindDefinitionsTool,
    GetWorkspaceInfoTool,
    GitCommitTool,
    GitDiffTool,
    GitLogTool,
    GitStatusTool,
    OpenWorkspaceTool,
    PreviewCodeEditTool,
    ReadSourceFileTool,
    RevertCodeEditTool,
    RunProjectTestsTool,
    RunTerminalCommandTool,
    SearchCodeTool,
)
from app.tools.registry import ToolRegistry


@pytest.fixture
def temp_dev_environment(tmp_path):
    """Create a temporary project workspace with sample files and a test database."""
    # Setup test DB
    db_file = tmp_path / "test_dev.db"
    db_settings = DatabaseSettings(url=f"sqlite:///{db_file}")
    db_mgr = DatabaseManager(db_settings)
    with db_mgr.transaction() as conn:
        initialize_database_schema(conn)

    audit_repo = AuditRepository(db_mgr)
    workspace_repo = WorkspaceRepository(db_mgr)
    sec_settings = SecuritySettings(default_permission="read", restricted_execution=True)
    sec_manager = SecurityManager(sec_settings, audit_repo=audit_repo)

    # Setup sample project workspace on disk
    project_root = tmp_path / "sample_project"
    project_root.mkdir()

    # Python/FastAPI project structure
    (project_root / "pyproject.toml").write_text('[project]\nname = "demo-api"\ndependencies = ["fastapi", "uvicorn", "pytest"]\n', encoding="utf-8")
    (project_root / "main.py").write_text('from fastapi import FastAPI\n\napp = FastAPI()\n\n@app.get("/login")\ndef login():\n    return {"token": "sample_jwt_123"}\n', encoding="utf-8")
    (project_root / "auth.py").write_text('def authenticate_user(username: str, secret: str):\n    if not secret:\n        return False\n    return True\n', encoding="utf-8")

    tests_dir = project_root / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_main.py").write_text('def test_sample():\n    assert 1 == 1\n', encoding="utf-8")

    # Sensitive files
    (project_root / ".env").write_text('DATABASE_URL="postgres://admin:secret123@localhost/db"\nSECRET_KEY="sk-123456789012345678901234"\n', encoding="utf-8")
    (project_root / "id_rsa").write_text('-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA...\n-----END RSA PRIVATE KEY-----\n', encoding="utf-8")

    # Ignored directory
    venv_dir = project_root / ".venv"
    venv_dir.mkdir()
    (venv_dir / "lib.py").write_text("# Virtualenv file\n", encoding="utf-8")

    # Git directory
    (project_root / ".git").mkdir()

    # Mock terminal command runner
    def mock_runner(cmd_tokens, cwd):
        cmd_str = " ".join(cmd_tokens)
        if "git status" in cmd_str:
            return ExecutionResult(success=True, exit_code=0, stdout="## main\n M auth.py\n?? new_file.py\n", stderr="", duration=0.05)
        elif "git diff" in cmd_str:
            return ExecutionResult(success=True, exit_code=0, stdout="--- a/auth.py\n+++ b/auth.py\n@@ -1 +1 @@\n-def old()\n+def new()\n", stderr="", duration=0.05)
        elif "git branch" in cmd_str:
            return ExecutionResult(success=True, exit_code=0, stdout="* main\n  dev\n", stderr="", duration=0.02)
        elif "git log" in cmd_str:
            return ExecutionResult(success=True, exit_code=0, stdout="a1b2c3d|Dev|2026-10-01|Add auth\n", stderr="", duration=0.03)
        elif "git commit" in cmd_str:
            return ExecutionResult(success=True, exit_code=0, stdout="[main a1b2c3d] Commit message\n", stderr="", duration=0.04)
        elif "pytest" in cmd_str:
            return ExecutionResult(success=True, exit_code=0, stdout="==== 2 passed in 0.04s ====\n", stderr="", duration=0.1)
        elif "npm test" in cmd_str:
            return ExecutionResult(success=True, exit_code=0, stdout="Tests: 3 passed, 3 total\n", stderr="", duration=0.2)
        elif "echo" in cmd_str:
            return ExecutionResult(success=True, exit_code=0, stdout="echo test output\n", stderr="", duration=0.01)
        else:
            return ExecutionResult(success=True, exit_code=0, stdout="Executed", stderr="", duration=0.01)

    secret_protector = SecretProtector()
    workspace_manager = WorkspaceManager(repository=workspace_repo, secret_protector=secret_protector)
    workspace = workspace_manager.open_workspace(project_root, name="sample_project")

    terminal = ControlledTerminal(workspace_manager=workspace_manager, secret_protector=secret_protector, custom_runner=mock_runner)
    code_reader = CodeReader(workspace_manager=workspace_manager)
    code_editor = CodeEditor(workspace_manager=workspace_manager)
    test_runner = TestRunner(workspace_manager=workspace_manager, terminal=terminal)
    git_manager = GitManager(workspace_manager=workspace_manager, terminal=terminal)
    indexer = ProjectIndexer(secret_protector=secret_protector)
    analyzer = ProjectAnalyzer(workspace_manager=workspace_manager, code_reader=code_reader, indexer=indexer)

    return {
        "db": db_mgr,
        "workspace_repo": workspace_repo,
        "sec_manager": sec_manager,
        "project_root": project_root,
        "workspace_manager": workspace_manager,
        "workspace": workspace,
        "secret_protector": secret_protector,
        "terminal": terminal,
        "code_reader": code_reader,
        "code_editor": code_editor,
        "test_runner": test_runner,
        "git_manager": git_manager,
        "indexer": indexer,
        "analyzer": analyzer,
        "tmp_path": tmp_path,
    }


# =============================================================================
# SCENARIO 1: Project Detection
# =============================================================================
def test_scenario_01_project_detection(temp_dev_environment):
    root = temp_dev_environment["project_root"]
    metadata = ProjectDetector.detect(root)

    assert metadata.project_type in (ProjectType.PYTHON, ProjectType.FASTAPI)
    assert "Python" in metadata.languages
    assert "FastAPI" in metadata.frameworks
    assert "main.py" in metadata.entry_points
    assert "pytest" in metadata.test_frameworks


# =============================================================================
# SCENARIO 2: Workspace Restrictions
# =============================================================================
def test_scenario_02_workspace_restrictions(temp_dev_environment):
    wm: WorkspaceManager = temp_dev_environment["workspace_manager"]
    tmp_path: Path = temp_dev_environment["tmp_path"]

    # Valid internal file
    valid_file = wm.validate_and_resolve_path("main.py")
    assert valid_file.exists()

    # External path outside workspace root
    external_file = tmp_path / "external_secret.txt"
    external_file.write_text("outside data", encoding="utf-8")

    with pytest.raises(WorkspaceSecurityError):
        wm.validate_and_resolve_path(external_file)


# =============================================================================
# SCENARIO 3: File Filtering & Ignored Directories
# =============================================================================
def test_scenario_03_file_filtering(temp_dev_environment):
    indexer: ProjectIndexer = temp_dev_environment["indexer"]
    root = temp_dev_environment["project_root"]

    index = indexer.index_workspace(root)
    indexed_paths = [f.relative_path for f in index.files]

    # main.py, auth.py, tests/test_main.py must be indexed
    assert "main.py" in indexed_paths
    assert "auth.py" in indexed_paths
    assert "tests/test_main.py" in indexed_paths

    # .venv files and .env files must be strictly excluded
    for p in indexed_paths:
        assert not p.startswith(".venv")
        assert ".env" not in p
        assert "id_rsa" not in p


# =============================================================================
# SCENARIO 4: Code Search
# =============================================================================
def test_scenario_04_code_search(temp_dev_environment):
    cr: CodeReader = temp_dev_environment["code_reader"]

    # Search for login endpoint
    matches = cr.search_code("login")
    assert len(matches) >= 1
    assert matches[0].file_path == "main.py"
    assert "/login" in matches[0].line_content
    assert matches[0].line_number > 0

    # Search regex
    regex_matches = cr.search_code(r"def\s+authenticate_user", is_regex=True)
    assert len(regex_matches) == 1
    assert regex_matches[0].file_path == "auth.py"
    assert "authenticate_user" in regex_matches[0].line_content


# =============================================================================
# SCENARIO 5: Project Indexing
# =============================================================================
def test_scenario_05_project_indexing(temp_dev_environment):
    indexer: ProjectIndexer = temp_dev_environment["indexer"]
    root = temp_dev_environment["project_root"]

    index = indexer.index_workspace(root)
    assert index.total_files >= 3
    assert index.categories.get("source", 0) >= 2
    assert index.categories.get("test", 0) >= 1
    assert index.categories.get("config", 0) >= 1
    assert "Python" in index.languages


# =============================================================================
# SCENARIO 6: Secret File Filtering
# =============================================================================
def test_scenario_06_secret_file_filtering(temp_dev_environment):
    cr: CodeReader = temp_dev_environment["code_reader"]
    sp: SecretProtector = temp_dev_environment["secret_protector"]

    # Secret files must be blocked by policy
    assert sp.is_secret_file(".env") is True
    assert sp.is_secret_file("id_rsa") is True
    assert sp.is_secret_file("credentials.json") is True
    assert sp.is_secret_file("main.py") is False

    with pytest.raises(PermissionError):
        cr.read_file(".env")

    with pytest.raises(PermissionError):
        cr.read_file("id_rsa")


# =============================================================================
# SCENARIO 7: Command Classification
# =============================================================================
def test_scenario_07_command_classification(temp_dev_environment):
    term: ControlledTerminal = temp_dev_environment["terminal"]

    # SAFE
    c1 = term.classify_command("git status")
    assert c1.risk_level == RiskLevel.SAFE

    c2 = term.classify_command("pytest tests/")
    assert c2.risk_level == RiskLevel.SAFE

    # CONFIRM_REQUIRED
    c3 = term.classify_command("pip install requests")
    assert c3.risk_level == RiskLevel.CONFIRM_REQUIRED

    c4 = term.classify_command('git commit -m "fix issue"')
    assert c4.risk_level == RiskLevel.CONFIRM_REQUIRED

    # DANGEROUS / BLOCKED
    c5 = term.classify_command("git push origin main")
    assert c5.risk_level == RiskLevel.DANGEROUS_BLOCKED

    c6 = term.classify_command("format C:")
    assert c6.risk_level == RiskLevel.DANGEROUS_BLOCKED


# =============================================================================
# SCENARIO 8: Command Blocking
# =============================================================================
def test_scenario_08_command_blocking(temp_dev_environment):
    term: ControlledTerminal = temp_dev_environment["terminal"]

    # Destructive directory delete
    with pytest.raises(TerminalSecurityError):
        term.execute("rmdir /s C:\\")

    # Destructive rm -rf
    with pytest.raises(TerminalSecurityError):
        term.execute("rm -rf /")

    # Command chaining with dangerous payload
    with pytest.raises(TerminalSecurityError):
        term.execute("pytest && format D:")


# =============================================================================
# SCENARIO 9: Safe Command Execution
# =============================================================================
def test_scenario_09_safe_command_execution(temp_dev_environment):
    term: ControlledTerminal = temp_dev_environment["terminal"]

    res = term.execute("git status")
    assert res.success is True
    assert res.exit_code == 0
    assert "## main" in res.stdout
    assert res.duration >= 0.0


# =============================================================================
# SCENARIO 10: Permission Enforcement & Security Manager
# =============================================================================
def test_scenario_10_permission_enforcement(temp_dev_environment):
    sec_mgr: SecurityManager = temp_dev_environment["sec_manager"]
    editor: CodeEditor = temp_dev_environment["code_editor"]

    # ApplyCodeEditTool is CONFIRM_REQUIRED
    tool = ApplyCodeEditTool(editor)
    assert tool.required_permission == PermissionLevel.CONFIRM_REQUIRED

    # Test auto denial when no confirmation handler registered
    with pytest.raises(Exception):
        sec_mgr.authorize("apply_code_edit", tool.required_permission)

    # Register confirmation handler that accepts
    sec_mgr.set_confirmation_handler(lambda action, level, ctx: True)
    assert sec_mgr.authorize("apply_code_edit", tool.required_permission) is True

    # Register confirmation handler that rejects
    sec_mgr.set_confirmation_handler(lambda action, level, ctx: False)
    with pytest.raises(Exception):
        sec_mgr.authorize("apply_code_edit", tool.required_permission)


# =============================================================================
# SCENARIO 11: Terminal Output Capture & Secret Redaction
# =============================================================================
def test_scenario_11_terminal_output_capture(temp_dev_environment):
    sp: SecretProtector = temp_dev_environment["secret_protector"]

    raw_output = "API Response: sk-1234567890abcdef1234567890 and access_token: 'secret_token_val_123'"
    redacted = sp.redact_secrets(raw_output)

    assert "sk-" not in redacted
    assert "[REDACTED" in redacted
    assert "secret_token_val_123" not in redacted


# =============================================================================
# SCENARIO 12: Code Patch Generation
# =============================================================================
def test_scenario_12_code_patch_generation(temp_dev_environment):
    editor: CodeEditor = temp_dev_environment["code_editor"]

    patch = editor.modify_snippet(
        file_path="auth.py",
        target_snippet="return True",
        replacement_snippet="return True # Verified",
    )

    assert patch.diff != ""
    assert "--- a/auth.py" in patch.diff
    assert "+++ b/auth.py" in patch.diff
    assert "-    return True" in patch.diff
    assert "+    return True # Verified" in patch.diff


# =============================================================================
# SCENARIO 13: Diff Preview Without File Mutation
# =============================================================================
def test_scenario_13_diff_preview(temp_dev_environment):
    editor: CodeEditor = temp_dev_environment["code_editor"]
    root = temp_dev_environment["project_root"]
    auth_file = root / "auth.py"

    original_text = auth_file.read_text(encoding="utf-8")

    patch = editor.modify_snippet(
        file_path="auth.py",
        target_snippet="def authenticate_user",
        replacement_snippet="def authenticate_user_v2",
    )

    # Disk file must remain unchanged during preview
    current_text = auth_file.read_text(encoding="utf-8")
    assert current_text == original_text
    assert "def authenticate_user_v2" not in current_text
    assert patch.status == "preview"


# =============================================================================
# SCENARIO 14: Patch Reversion & Backup Rollback
# =============================================================================
def test_scenario_14_patch_rejection_and_revert(temp_dev_environment):
    editor: CodeEditor = temp_dev_environment["code_editor"]
    root = temp_dev_environment["project_root"]
    auth_file = root / "auth.py"

    original_content = auth_file.read_text(encoding="utf-8")

    # Apply patch
    patch = editor.modify_snippet(
        file_path="auth.py",
        target_snippet="return True",
        replacement_snippet="return False # Modified",
    )
    applied = editor.apply_patch(patch)
    assert applied.status == "applied"
    assert "return False # Modified" in auth_file.read_text(encoding="utf-8")
    assert applied.backup_path is not None
    assert Path(applied.backup_path).is_file()

    # Revert patch
    reverted = editor.revert_patch(applied)
    assert reverted is True
    assert auth_file.read_text(encoding="utf-8") == original_content


# =============================================================================
# SCENARIO 15: Test Runner & Output Parsing
# =============================================================================
def test_scenario_15_test_runner(temp_dev_environment):
    runner: TestRunner = temp_dev_environment["test_runner"]

    cmd = runner.detect_test_command()
    assert cmd == "pytest"

    res = runner.run_tests()
    assert res.success is True
    assert res.passed == 2
    assert res.failed == 0
    assert "2 passed" in res.summary


# =============================================================================
# SCENARIO 16: Git Status Inspection
# =============================================================================
def test_scenario_16_git_status(temp_dev_environment):
    git: GitManager = temp_dev_environment["git_manager"]

    status = git.get_status()
    assert status["branch"] == "main"
    assert "auth.py" in status["modified"]
    assert "new_file.py" in status["untracked"]


# =============================================================================
# SCENARIO 17: Git Diff Inspection
# =============================================================================
def test_scenario_17_git_diff(temp_dev_environment):
    git: GitManager = temp_dev_environment["git_manager"]

    diff_text = git.get_diff()
    assert "--- a/auth.py" in diff_text
    assert "+++ b/auth.py" in diff_text


# =============================================================================
# SCENARIO 18: Error Diagnostic Workflow
# =============================================================================
def test_scenario_18_error_analysis(temp_dev_environment):
    analyzer: ProjectAnalyzer = temp_dev_environment["analyzer"]

    traceback_sample = """
Traceback (most recent call last):
  File "main.py", line 6, in login
    return {"token": "sample_jwt_123"}
ZeroDivisionError: division by zero
    """

    diagnosis = analyzer.diagnose_error(traceback_sample)
    assert diagnosis.error_type == "ZeroDivisionError"
    assert diagnosis.source_file == "main.py"
    assert diagnosis.line_number == 6
    assert "division by zero" in diagnosis.explanation.lower()
    assert "guard clause" in diagnosis.suggested_fix.lower()
    assert diagnosis.relevant_code_snippet is not None


# =============================================================================
# SCENARIO 19: Bounded Context Selection & Code Chunking
# =============================================================================
def test_scenario_19_context_selection(temp_dev_environment):
    cr: CodeReader = temp_dev_environment["code_reader"]

    # Read specific line window
    result = cr.read_file("main.py", start_line=1, end_line=3, max_lines=5)
    assert result["start_line"] == 1
    assert result["end_line"] == 3
    assert result["line_count"] == 3
    assert "FastAPI" in result["content"]

    # Max lines clamp protects context
    big_result = cr.read_file("main.py", start_line=1, end_line=100, max_lines=2)
    assert big_result["line_count"] == 2


# =============================================================================
# SCENARIO 20: Workspace Path Security & Traversal Prevention
# =============================================================================
def test_scenario_20_workspace_path_security(temp_dev_environment):
    wm: WorkspaceManager = temp_dev_environment["workspace_manager"]

    # Traversal attack attempts
    with pytest.raises(WorkspaceSecurityError):
        wm.validate_and_resolve_path("../../../Windows/System32/cmd.exe")

    with pytest.raises(WorkspaceSecurityError):
        wm.validate_and_resolve_path("..\\..\\Windows\\win.ini")

    # Absolute Windows system folder attempts
    with pytest.raises(WorkspaceSecurityError):
        wm.validate_and_resolve_path("C:\\Windows\\System32")
