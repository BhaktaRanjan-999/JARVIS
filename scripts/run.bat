@echo off
REM ============================================================================
REM JARVIS Windows Desktop Launcher Script
REM ============================================================================
setlocal

cd /d "%~dp0\.."

REM Check if Python 3.13 is available
if exist "C:\Python313\python.exe" (
    set "PYTHON_EXE=C:\Python313\python.exe"
) else (
    set "PYTHON_EXE=python"
)

echo Starting JARVIS Desktop Assistant...
"%PYTHON_EXE%" main.py %*

endlocal
