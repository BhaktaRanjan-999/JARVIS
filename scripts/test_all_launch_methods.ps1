$ErrorActionPreference = "Stop"
$exe = "$env:LOCALAPPDATA\Programs\JARVIS\JARVIS.exe"
$user_data = "$env:LOCALAPPDATA\JARVIS"
$start_menu_lnk = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\JARVIS\JARVIS.lnk"
$arbitrary_dir = "$env:USERPROFILE"

Write-Host "=========================================================="
Write-Host "VERIFYING ALL LAUNCH METHODS AND INTEGRATIONS"
Write-Host "=========================================================="

# A. Start Menu Shortcut Verification
Write-Host "`n[A] Start Menu Shortcut Check:"
if (Test-Path $start_menu_lnk) {
    Write-Host "[OK] Start Menu shortcut found at $start_menu_lnk"
    $sh = New-Object -ComObject WScript.Shell
    $sc = $sh.CreateShortcut($start_menu_lnk)
    Write-Host "  Shortcut Target: $($sc.TargetPath)"
    Write-Host "  Shortcut WorkingDirectory: $($sc.WorkingDirectory)"
    if ($sc.TargetPath -eq $exe) {
        Write-Host "[OK] Shortcut target accurately matches installed executable."
    } else {
        Write-Error "Shortcut target mismatch!"
    }
} else {
    Write-Error "Start menu shortcut does not exist!"
}

# B. Launch from Unrelated Arbitrary Directory
Write-Host "`n[B] Launching from Unrelated Directory ($arbitrary_dir)..."
$p_arb = Start-Process -FilePath $exe -WorkingDirectory $arbitrary_dir -PassThru
Start-Sleep -Seconds 4
$p_arb.Refresh()
$alive_arb = -not $p_arb.HasExited
Write-Host "Process ID: $($p_arb.Id), Is Alive: $alive_arb, HWND: $($p_arb.MainWindowHandle)"
if (-not $alive_arb) {
    Write-Error "Launch from arbitrary directory failed!"
}
Stop-Process -Id $p_arb.Id -Force
Write-Host "[OK] Arbitrary directory launch verified."

# C. Launch with --minimized (Tray mode)
Write-Host "`n[C] Launching with --minimized (Tray mode)..."
$p_min = Start-Process -FilePath $exe -ArgumentList "--minimized" -WorkingDirectory "C:\Windows\System32" -PassThru
Start-Sleep -Seconds 4
$p_min.Refresh()
$alive_min = -not $p_min.HasExited
Write-Host "Process ID: $($p_min.Id), Is Alive: $alive_min, HWND: $($p_min.MainWindowHandle)"
if (-not $alive_min) {
    Write-Error "Launch with --minimized failed!"
}
Stop-Process -Id $p_min.Id -Force
Write-Host "[OK] Minimized tray launch verified."

# D. Verify Application Catalog & Resolution
Write-Host "`n[D] Verifying Automatic Application Catalog and Tools..."
python -c "
from app.tools.builtin.app_launcher import ControlledAppRegistry
apps = ControlledAppRegistry.get_catalog()
print(f'Catalog apps discovered: {len(apps)}')
assert len(apps) >= 180, f'Expected >= 180 apps, got {len(apps)}'
approved, app, err = ControlledAppRegistry.resolve_app_details('notepad')
assert approved and app, 'Failed to resolve Notepad'
print(f'Notepad resolved: {app.display_name} -> {app.executable}')
"

# E. Verify User Data Directory Contents & Permissions
Write-Host "`n[E] Verifying User Data Directory Structure..."
$db_path = "$user_data\data\jarvis.db"
$log_path = "$user_data\data\logs\jarvis.log"
if (Test-Path $db_path) {
    $db_size = (Get-Item $db_path).Length
    Write-Host "[OK] Database active: $db_path ($db_size bytes)"
} else {
    Write-Error "Database file missing at $db_path!"
}

if (Test-Path $log_path) {
    $log_size = (Get-Item $log_path).Length
    Write-Host "[OK] Log active: $log_path ($log_size bytes)"
} else {
    Write-Host "[INFO] Log path: $log_path"
}

# F. Ensure System32 data directory was NEVER created
$sys32_data = "C:\Windows\System32\data"
if (Test-Path $sys32_data) {
    Write-Error "CRITICAL: $sys32_data exists!"
} else {
    Write-Host "[OK] $sys32_data confirmed absent."
}

Write-Host "`n=========================================================="
Write-Host "ALL VERIFICATION CHECKS COMPLETED SUCCESSFULLY!"
Write-Host "=========================================================="
