"""Tests for Skill 5: Read-Only File Search Tool."""

from pathlib import Path
import pytest
from app.security.permissions import PermissionLevel
from app.tools.builtin.file_search import FileSearchInput, FileSearchTool


@pytest.fixture
def mock_filesystem(tmp_path):
    """Create a temporary test directory tree with varied file types and hidden folders."""
    # Create normal test files
    (tmp_path / "project_alpha.pdf").write_text("dummy pdf content")
    (tmp_path / "budget_2026.xlsx").write_text("dummy excel")
    (tmp_path / "meeting_notes.docx").write_text("dummy doc")
    (tmp_path / "shri_enterprises_report.pdf").write_text("dummy shri enterprise report")
    (tmp_path / "script.py").write_text("print('hello')")

    # Create subfolder
    sub = tmp_path / "subfolder"
    sub.mkdir()
    (sub / "nested_project_doc.pdf").write_text("dummy nested pdf")

    # Create excluded/hidden folder
    hidden = tmp_path / ".git"
    hidden.mkdir()
    (hidden / "hidden_project.pdf").write_text("git internal file")

    return tmp_path


def test_file_search_metadata():
    """Verify file search tool metadata and required permissions."""
    tool = FileSearchTool()
    assert tool.name == "file_search"
    assert tool.required_permission == PermissionLevel.READ
    assert tool.input_schema == FileSearchInput


def test_file_search_query_parsing():
    """Verify natural language query parsing identifies keywords and extensions."""
    # 1. "Find my PDF files" -> .pdf
    kw1, ext1 = FileSearchTool._parse_query_intent("Find my PDF files")
    assert ".pdf" in ext1

    # 2. "Find files named project" -> keyword 'project'
    kw2, ext2 = FileSearchTool._parse_query_intent("Find files named project")
    assert "project" in kw2

    # 3. "Find the Shri Enterprises project" -> keywords 'shri', 'enterprises', 'project'
    kw3, ext3 = FileSearchTool._parse_query_intent("Find the Shri Enterprises project")
    assert "shri" in kw3
    assert "enterprises" in kw3
    assert "project" in kw3


def test_file_search_find_pdf_files(mock_filesystem):
    """Verify finding PDF files via natural language query."""
    tool = FileSearchTool()
    res = tool.execute(FileSearchInput(
        query="Find my PDF files",
        search_directory=str(mock_filesystem),
    ))

    assert res.success is True
    data = res.data
    # Should find project_alpha.pdf, shri_enterprises_report.pdf, nested_project_doc.pdf
    # Should NOT find hidden_project.pdf (.git is excluded)
    filenames = [m["name"] for m in data["matches"]]
    assert "project_alpha.pdf" in filenames
    assert "shri_enterprises_report.pdf" in filenames
    assert "nested_project_doc.pdf" in filenames
    assert "hidden_project.pdf" not in filenames
    assert "budget_2026.xlsx" not in filenames


def test_file_search_by_keyword(mock_filesystem):
    """Verify finding files by keyword (e.g. 'Shri Enterprises')."""
    tool = FileSearchTool()
    res = tool.execute(FileSearchInput(
        query="Find the Shri Enterprises project",
        search_directory=str(mock_filesystem),
    ))

    assert res.success is True
    filenames = [m["name"] for m in res.data["matches"]]
    assert "shri_enterprises_report.pdf" in filenames
    assert "budget_2026.xlsx" not in filenames


def test_file_search_by_explicit_extension(mock_filesystem):
    """Verify file search with explicit file_extension parameter."""
    tool = FileSearchTool()
    res = tool.execute(FileSearchInput(
        query="budget",
        search_directory=str(mock_filesystem),
        file_extension=".xlsx",
    ))

    assert res.success is True
    assert res.data["count"] == 1
    assert res.data["matches"][0]["name"] == "budget_2026.xlsx"


def test_file_search_empty_query():
    """Verify empty query returns failure."""
    tool = FileSearchTool()
    res = tool.execute(FileSearchInput(query="   "))
    assert res.success is False
    assert "cannot be empty" in res.error.lower()


def test_file_search_nonexistent_directory():
    """Verify searching in a nonexistent directory fails gracefully."""
    tool = FileSearchTool()
    res = tool.execute(FileSearchInput(
        query="test",
        search_directory="C:\\NonExistent_Fake_Dir_12345",
    ))
    assert res.success is False
    assert "does not exist" in res.error.lower()
