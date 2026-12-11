# JARVIS Controlled Coding & Developer Subsystem Architecture (Phase 12)

## 1. Overview

Phase 12 adds a controlled, secure developer agent subsystem to the JARVIS Windows Desktop AI Assistant. The developer subsystem empowers JARVIS to inspect software projects, understand codebases, diagnose test and runtime failures, execute safe development commands, propose unified diff edits, and manage local Git state—while maintaining strict security boundaries.

### Core Security & Architectural Principles

1. **Zero Unrestricted Execution**:
   - The developer agent **never** receives raw, unrestricted OS or shell access.
   - All filesystem, terminal, test, and Git operations pass through the existing `ToolRegistry` and `SecurityManager`.
2. **Strict Workspace Containment**:
   - Every file read, edit, search, and command execution is strictly bound to an explicitly registered workspace directory.
   - Path traversal attempts (`../`), relative escaping, and accesses to forbidden system paths (`C:\Windows`, `C:\Program Files`, root directories) are strictly blocked with `WorkspaceSecurityError`.
3. **Secret Protection & Automated Redaction**:
   - Sensitive project files (`.env`, `.env.*`, `*.key`, `*.pem`, `id_rsa`, `credentials.json`) are blocked from reading and indexing.
   - Output redaction scrubs API tokens (`sk-...`, `ghp_...`, `AKIA...`, `glpat-...`), JWTs, and private keys from terminal outputs and command logs before exposing them to the AI context.
4. **Command Risk Classification & Destructive Operation Guard**:
   - Commands are classified into `SAFE`, `CONFIRM_REQUIRED`, and `DANGEROUS_BLOCKED`.
   - Destructive commands (`rm -rf`, `rmdir /s`, `format`, `del /f /q`, `mkfs`, raw `git push`) and shell chaining (`&&`, `;`, `|`, `powershell.exe`, `cmd.exe`) are rejected outright.
5. **Deterministic Edit Previews, Backups, and Rollback**:
   - Code edits generate unified diffs (`--- / +++`) for user review before modification.
   - Automated file backups are written to `.jarvis/backups/` before any file write, enabling one-click reversibility.
6. **Provider-Independent AI Tool Calling**:
   - 16 specialized developer tools registered in the central `ToolRegistry`, integrating seamlessly with both OpenAI and Mock AI providers.

---

## 2. Architecture Diagram

```
+-----------------------------------------------------------------------------------------+
|                               JARVIS Core Application                                   |
|                                                                                         |
|   +--------------------+     +---------------------+     +--------------------------+   |
|   |  OpenAI / Mock AI  | --> |     ToolRegistry    | --> |     SecurityManager      |   |
|   |   Reasoning Layer  |     | (16 Developer Tools)|     | (READ/SAFE/CONFIRM/DENY) |   |
|   +--------------------+     +---------------------+     +--------------------------+   |
|                                         |                                               |
|                                         v                                               |
|               +----------------------------------------------------+                    |
|               |              Developer Subsystem Core              |                    |
|               +----------------------------------------------------+                    |
|                 |                   |                  |                                |
|        +--------+--------+   +------+------+   +-------+-------+                        |
|        | WorkspaceManager|   |SecretProtector| |ProjectDetector|                        |
|        +-----------------+   +-------------+   +---------------+                        |
|                 |                   |                  |                                |
|        +--------+--------+   +------+------+   +-------+-------+                        |
|        | ProjectIndexer  |   | CodeReader  |   |  CodeEditor   |                        |
|        +-----------------+   +-------------+   +---------------+                        |
|                 |                   |                  |                                |
|        +--------+--------+   +------+------+   +-------+-------+                        |
|        |ControlledTerminal|  | TestRunner  |   |  GitManager   |                        |
|        +-----------------+   +-------------+   +---------------+                        |
|                 |                   |                  |                                |
|        +--------+--------+   +------+------+   +-------+-------+                        |
|        | ProjectAnalyzer |   |IterativeDbg |   | MockGitHubSvc |                        |
|        +-----------------+   +-------------+   +---------------+                        |
|                                         |                                               |
|                                         v                                               |
|               +----------------------------------------------------+                    |
|               |          SQLite Database (Migration 004)           |                    |
|               |  - workspaces    - code_patches    - test_runs     |                    |
|               +----------------------------------------------------+                    |
|                                         |                                               |
|                                         v                                               |
|               +----------------------------------------------------+                    |
|               |        PySide6 DeveloperManagerDialog (UI)         |                    |
|               | Overview/Arch | Code Search | Tests | Git Status   |                    |
|               +----------------------------------------------------+                    |
+-----------------------------------------------------------------------------------------+
```

---

## 3. Core Components

### 3.1 Workspace Management (`app/developer/workspace.py`)
- **`WorkspaceManager`**:
  - Maintains the active development workspace directory and tracks open workspaces via SQLite (`workspaces` table).
  - Enforces path containment using canonical path resolution (`Path.resolve()`).
  - Guards against system paths (`C:\`, `C:\Windows`, `C:\Program Files`, root user profiles).
  - Enforces `is_within_workspace(target_path)` checks on every filesystem action.

### 3.2 Secret Protection (`app/developer/secrets.py`)
- **`SecretProtector`**:
  - Contains regex patterns and file extension masks for sensitive files:
    - `.env`, `.env.local`, `.env.production`
    - `*.key`, `*.pem`, `*.pkcs12`, `id_rsa`, `id_ed25519`
    - `credentials.json`, `auth.json`, `secrets.yaml`
  - Redacts sensitive credentials from command standard output and error:
    - OpenAI / Anthropic API keys (`sk-[a-zA-Z0-9_\-]{20,}`)
    - GitHub Personal Access Tokens (`ghp_[a-zA-Z0-9]{36}`)
    - AWS Access Keys (`AKIA[0-9A-Z]{16}`)
    - GitLab tokens (`glpat-[0-9a-zA-Z_\-]{20}`)
    - JSON Web Tokens (`eyJ[a-zA-Z0-9_\-]+\.eyJ...`)
    - RSA / SSH Private Key blocks

### 3.3 Project Detection & Indexing (`app/developer/detector.py`, `app/developer/indexer.py`)
- **`ProjectDetector`**:
  - Inspects project root markers (`pyproject.toml`, `requirements.txt`, `package.json`, `pom.xml`, `build.gradle`, `.git`).
  - Identifies project type (`PYTHON`, `FASTAPI`, `NODE`, `NEXTJS`, `JAVA`, `GENERIC`), dependencies, frameworks, entry points, and test framework (`pytest`, `npm_test`, `jest`).
- **`ProjectIndexer`**:
  - Scans workspace while skipping ignored directories (`.git`, `node_modules`, `venv`, `.venv`, `__pycache__`, `dist`, `build`, `.next`).
  - Categorizes files into `source`, `test`, `config`, `docs`, and `dependency`.
  - Collects token estimates, file sizes, and language breakdown.

### 3.4 Bounded Code Reading & Search (`app/developer/code_reader.py`)
- **`CodeReader`**:
  - Reads source files with windowing (`start_line`, `end_line`, `max_lines` default 300) to protect context window limits.
  - Formats source lines with 1-indexed line numbers (`123: def authenticate():`).
  - Implements regex and literal code search with context lines before and after matches.
  - Extracts symbol definitions (`def`, `class`, `function`, `const`).

### 3.5 Controlled Terminal Execution (`app/developer/terminal.py`)
- **`ControlledTerminal`**:
  - Validates and parses commands using Python `shlex.split`.
  - Classifies commands:
    - **`SAFE`**: `pytest`, `npm test`, `git status`, `git diff`, `git log`, `python -m unittest`, `tsc --noEmit`.
    - **`CONFIRM_REQUIRED`**: `npm install`, `pip install`, `git commit`, `git checkout`, `build` scripts.
    - **`DANGEROUS_BLOCKED`**: `rm -rf`, `rmdir /s`, `format`, `del /f /s /q`, raw `git push`, interactive shells (`powershell`, `cmd`, `bash`), shell chaining (`&&`, `||`, `;`, `|`).
  - Enforces working directory containment within active workspace.
  - Enforces command timeouts (default 60 seconds).
  - Captures and redacts `stdout` and `stderr`.

### 3.6 Code Editing, Unified Diffs & Backups (`app/developer/code_editor.py`)
- **`CodeEditor`**:
  - Generates unified diffs (`--- / +++`) using `difflib.unified_diff`.
  - Creates timestamped backups in `.jarvis/backups/` before modifying any target file.
  - Records patch metadata in `code_patches` table in SQLite (`status`: `applied`, `reverted`).
  - Applies patches with confirmation checks and provides atomic rollback capability (`revert_patch`).

### 3.7 Test Runner & Diagnostics (`app/developer/test_runner.py`, `app/developer/analyzer.py`)
- **`TestRunner`**:
  - Detects project test command automatically or allows custom overrides.
  - Executes test suites via `ControlledTerminal`.
  - Parses pass/fail/error counts and test summaries for Pytest, Jest, and npm test runners.
  - Records test run history in `test_runs` database table.
- **`ProjectAnalyzer`**:
  - Synthesizes architecture summaries (project structure, frameworks, entry points, test configuration).
  - Analyzes traceback and test failure logs, extracts fault line numbers, inspects matching source files, and produces diagnostic recommendations.

### 3.8 Controlled Git Integration (`app/developer/git_manager.py`)
- **`GitManager`**:
  - Validates repository status (`.git` existence).
  - Retrieves structured status (`branch`, `modified`, `staged`, `untracked`, `clean`).
  - Retrieves working tree and staged diffs (`git diff`, `git diff --staged`).
  - Retrieves commit history with formatted log outputs (`git log -n <limit>`).
  - Allows local staging and committing (`git commit`) with `CONFIRM_REQUIRED` permission.
  - Strictly prevents direct `git push` to protect remote repositories from unauthorized automation.

---

## 4. Developer Tools Reference

The 16 registered developer tools in `app/tools/builtin/developer_tools.py`:

| Tool Name | Permission Level | Description |
|---|---|---|
| `open_workspace` | `SAFE_EXECUTE` | Open/set active project workspace directory. |
| `get_workspace_info` | `READ` | Get path, configuration, and detected project metadata. |
| `analyze_project` | `READ` | Analyze project structure, dependencies, frameworks, and tests. |
| `read_source_file` | `READ` | Read relevant lines of a source file with line numbers. |
| `search_code` | `READ` | Search source code for identifiers or patterns with context. |
| `find_definitions` | `READ` | Find definitions of functions, classes, or symbols in project. |
| `run_terminal_command`| `SAFE_EXECUTE` | Execute an approved dev command within workspace bounds. |
| `preview_code_edit` | `SAFE_EXECUTE` | Preview unified diff for proposed code replacement. |
| `apply_code_edit` | `CONFIRM_REQUIRED` | Apply code modification with backup and diff tracking. |
| `revert_code_edit` | `CONFIRM_REQUIRED` | Revert previously applied patch back to backup state. |
| `run_project_tests` | `SAFE_EXECUTE` | Run project test suite and return pass/fail metrics. |
| `diagnose_error` | `READ` | Parse error/stack trace, locate source code, suggest fix. |
| `git_status` | `READ` | Check Git branch and modified/staged/untracked files. |
| `git_diff` | `READ` | Inspect working tree or staged Git diffs. |
| `git_log` | `READ` | Retrieve recent Git commit history. |
| `git_commit` | `CONFIRM_REQUIRED` | Commit staged changes to local Git repository. |

---

## 5. User Interface Integration

- **`DeveloperManagerDialog` (`app/ui/developer/dialog.py`)**:
  - Accessible via the **Developer** sidebar button in `MainWindow` or the **Developer Workspace...** system tray context menu action.
  - **Overview & Architecture Tab**: Displays workspace path, detected project type, languages, frameworks, entry points, and token counts. Provides "Analyze Workspace" action.
  - **Code Search Tab**: Interactive search query box with regex and case-sensitive checkboxes; displays matching lines and file paths in a structured table.
  - **Test Runner Tab**: Test command configuration, "Run Tests" trigger, live progress, and metrics summary (Passed, Failed, Errors).
  - **Git Status & Diff Tab**: Current branch display, modified/untracked files tree, and side-by-side / unified diff viewer.

---

## 6. Verification and Test Coverage

Phase 12 is verified with 20 dedicated scenario tests in `tests/test_developer_phase12.py`:
1. `test_scenario_01_project_detection`: Verifies framework, language, entry point, and test runner inference.
2. `test_scenario_02_workspace_restrictions`: Verifies boundary containment and external access rejection.
3. `test_scenario_03_file_filtering`: Verifies indexer ignores `.venv`, `.git`, and build folders.
4. `test_scenario_04_code_search`: Verifies keyword and regex code searching with context lines.
5. `test_scenario_05_project_indexing`: Verifies file categorization and token estimation.
6. `test_scenario_06_secret_file_filtering`: Verifies `.env` and `id_rsa` are shielded from AI reading.
7. `test_scenario_07_command_classification`: Verifies `SAFE`, `CONFIRM_REQUIRED`, and `DANGEROUS_BLOCKED` assignment.
8. `test_scenario_08_command_blocking`: Verifies destructive commands (`rm -rf`, `rmdir /s`, chaining) are blocked.
9. `test_scenario_09_safe_command_execution`: Verifies execution of whitelisted safe dev commands.
10. `test_scenario_10_permission_enforcement`: Verifies permission evaluation on developer tools.
11. `test_scenario_11_terminal_output_capture`: Verifies output capture and API key redaction.
12. `test_scenario_12_code_patch_generation`: Verifies unified diff creation with `--- / +++` formatting.
13. `test_scenario_13_diff_preview`: Verifies diff preview generation without writing changes to disk.
14. `test_scenario_14_patch_rejection_and_revert`: Verifies patch backup creation, application, and rollback.
15. `test_scenario_15_test_runner`: Verifies test runner command detection and output metric parsing.
16. `test_scenario_16_git_status`: Verifies Git branch detection and modified/untracked file categorization.
17. `test_scenario_17_git_diff`: Verifies unified diff retrieval for modified files in repository.
18. `test_scenario_18_error_analysis`: Verifies traceback parsing, fault line location, and diagnostic suggestions.
19. `test_scenario_19_context_selection`: Verifies bounded windowing and symbol definition retrieval.
20. `test_scenario_20_workspace_path_security`: Verifies forbidden system path rejection (`C:\Windows`, `C:\Program Files`).
