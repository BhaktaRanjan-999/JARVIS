@echo off
REM ============================================================================
REM JARVIS Windows Test Runner Script
REM ============================================================================
setlocal

cd /d "%~dp0\.."

if exist "C:\Python313\python.exe" (
    set "PYTHON_EXE=C:\Python313\python.exe"
) else (
    set "PYTHON_EXE=python"
)

echo Running JARVIS automated test suite...
"%PYTHON_EXE%" -m pytest tests/ -v %*

endlocal
