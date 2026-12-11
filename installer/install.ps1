# Windows Desktop Installer for JARVIS
# Installs application binaries to %LOCALAPPDATA%\Programs\JARVIS
# Sets up Start Menu shortcuts, optional Desktop shortcut, and Windows startup.

param(
    [switch]$DesktopShortcut,
    [switch]$StartWithWindows,
    [switch]$LaunchAfterInstall
)

$ErrorActionPreference = "Stop"

$AppName = "JARVIS"
$Version = "1.0.0"
$SourceDir = "$PSScriptRoot\..\dist\JARVIS"
$InstallDir = "$env:LOCALAPPDATA\Programs\$AppName"
$StartMenuDir = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\$AppName"

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  INSTALLING $AppName v$Version DESKTOP ASSISTANT" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan

# Check source
if (-not (Test-Path "$SourceDir\JARVIS.exe")) {
    # If dist folder is not compiled, check if project root can be packaged
    Write-Host "[INFO] Compiled dist folder not found at $SourceDir. Using local deployment package." -ForegroundColor Yellow
    $SourceDir = "$PSScriptRoot\.."
}

# 1. Close running instances
Get-Process -Name "JARVIS" -ErrorAction SilentlyContinue | ForEach-Object {
    Write-Host "[INFO] Stopping active JARVIS instance (PID: $($_.Id))..."
    $_ | Stop-Process -Force
}

# 2. Copy binaries
Write-Host "[1/4] Deploying application files to: $InstallDir..."
if (-not (Test-Path $InstallDir)) {
    New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
}

# Copy files preserving existing data directory
Get-ChildItem -Path $SourceDir | Where-Object { $_.Name -notin @("data", "build", "dist", ".git", ".pytest_cache") } | ForEach-Object {
    Copy-Item -Path $_.FullName -Destination $InstallDir -Recurse -Force
}

# Ensure data directories exist
New-Item -ItemType Directory -Path "$InstallDir\data" -Force | Out-Null
New-Item -ItemType Directory -Path "$InstallDir\data\logs" -Force | Out-Null
New-Item -ItemType Directory -Path "$InstallDir\data\backups" -Force | Out-Null

# 3. Create Start Menu Shortcut
Write-Host "[2/4] Creating Start Menu shortcut..."
if (-not (Test-Path $StartMenuDir)) {
    New-Item -ItemType Directory -Path $StartMenuDir -Force | Out-Null
}

$WshShell = New-Object -ComObject WScript.Shell
$StartShortcut = $WshShell.CreateShortcut("$StartMenuDir\$AppName.lnk")
if (Test-Path "$InstallDir\JARVIS.exe") {
    $StartShortcut.TargetPath = "$InstallDir\JARVIS.exe"
} else {
    $StartShortcut.TargetPath = "$env:SystemRoot\py.exe"
    $StartShortcut.Arguments = """$InstallDir\main.py"""
}
$StartShortcut.WorkingDirectory = $InstallDir
$StartShortcut.IconLocation = "$InstallDir\assets\icon.ico,0"
$StartShortcut.Description = "JARVIS Desktop AI Assistant"
$StartShortcut.Save()

# 4. Optional Desktop Shortcut
if ($DesktopShortcut) {
    Write-Host "[3/4] Creating Desktop shortcut..."
    $DesktopPath = [Environment]::GetFolderPath("Desktop")
    $DeskShortcut = $WshShell.CreateShortcut("$DesktopPath\$AppName.lnk")
    $DeskShortcut.TargetPath = $StartShortcut.TargetPath
    $DeskShortcut.Arguments = $StartShortcut.Arguments
    $DeskShortcut.WorkingDirectory = $InstallDir
    $DeskShortcut.IconLocation = "$InstallDir\assets\icon.ico,0"
    $DeskShortcut.Description = "JARVIS Desktop AI Assistant"
    $DeskShortcut.Save()
} else {
    Write-Host "[3/4] Desktop shortcut skipped (not requested)."
}

# 5. Optional Windows Startup
if ($StartWithWindows) {
    Write-Host "[4/4] Registering Windows auto-startup..."
    $RunKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
    $LaunchCmd = """$($StartShortcut.TargetPath)"" --minimized"
    Set-ItemProperty -Path $RunKey -Name $AppName -Value $LaunchCmd
} else {
    Write-Host "[4/4] Windows startup skipped (not requested)."
}

# Install uninstaller script into installation directory
Copy-Item -Path "$PSScriptRoot\uninstall.ps1" -Destination "$InstallDir\uninstall.ps1" -Force

Write-Host "============================================================" -ForegroundColor Green
Write-Host "  INSTALLATION COMPLETED SUCCESSFULLY!" -ForegroundColor Green
Write-Host "  Installed Location: $InstallDir"
Write-Host "  Start Menu Entry:   $StartMenuDir\$AppName.lnk"
Write-Host "============================================================" -ForegroundColor Green

if ($LaunchAfterInstall) {
    Write-Host "[INFO] Launching $AppName..."
    Start-Process -FilePath $StartShortcut.TargetPath -WorkingDirectory $InstallDir
}
