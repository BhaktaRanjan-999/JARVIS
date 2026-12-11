# Clean Uninstaller for JARVIS Windows Desktop Assistant
# Removes application binaries, shortcuts, and startup registrations.
# Prompts whether to keep or remove persistent user data (database, memory, configs).

param(
    [switch]$PurgeUserData,
    [switch]$Silent
)

$AppName = "JARVIS"
$InstallDir = "$env:LOCALAPPDATA\Programs\$AppName"
$StartMenuDir = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\$AppName"
$DesktopShortcut = "$([Environment]::GetFolderPath('Desktop'))\$AppName.lnk"
$RunKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"

Write-Host "============================================================" -ForegroundColor Yellow
Write-Host "  UNINSTALLING $AppName DESKTOP ASSISTANT" -ForegroundColor Yellow
Write-Host "============================================================" -ForegroundColor Yellow

# 1. Close any running process
Get-Process -Name "JARVIS" -ErrorAction SilentlyContinue | ForEach-Object {
    Write-Host "[INFO] Stopping active JARVIS process (PID: $($_.Id))..."
    $_ | Stop-Process -Force
}

# 2. Remove Windows Run key
if (Get-ItemProperty -Path $RunKey -Name $AppName -ErrorAction SilentlyContinue) {
    Write-Host "[1/4] Removing Windows auto-startup entry..."
    Remove-ItemProperty -Path $RunKey -Name $AppName -Force -ErrorAction SilentlyContinue
}

# 3. Remove Shortcuts
Write-Host "[2/4] Removing Start Menu and Desktop shortcuts..."
if (Test-Path $StartMenuDir) {
    Remove-Item -Path $StartMenuDir -Recurse -Force -ErrorAction SilentlyContinue
}
if (Test-Path $DesktopShortcut) {
    Remove-Item -Path $DesktopShortcut -Force -ErrorAction SilentlyContinue
}

# 4. Handle User Data vs Binaries
$DeleteUserData = $PurgeUserData
if (-not $Silent -and -not $PurgeUserData) {
    Write-Host ""
    Write-Host "USER DATA PRESERVATION:" -ForegroundColor Cyan
    Write-Host "Your JARVIS data includes stored memories, task automations, and database history."
    $Choice = Read-Host "Do you want to permanently delete your user data? (y/N)"
    if ($Choice -eq 'y' -or $Choice -eq 'Y') {
        $DeleteUserData = $true
    }
}

Write-Host "[3/4] Removing application binaries..."
if (Test-Path $InstallDir) {
    if ($DeleteUserData) {
        Write-Host "[4/4] Removing all files and user data..."
        Remove-Item -Path $InstallDir -Recurse -Force -ErrorAction SilentlyContinue
    } else {
        Write-Host "[4/4] Preserving user data in $InstallDir\data..."
        Get-ChildItem -Path $InstallDir | Where-Object { $_.Name -ne "data" } | ForEach-Object {
            Remove-Item -Path $_.FullName -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
}

Write-Host "============================================================" -ForegroundColor Green
Write-Host "  $AppName HAS BEEN SUCCESSFULLY UNINSTALLED." -ForegroundColor Green
if (-not $DeleteUserData) {
    Write-Host "  User data was safely preserved in: $InstallDir\data" -ForegroundColor Cyan
}
Write-Host "============================================================" -ForegroundColor Green
