$ErrorActionPreference = "Stop"
$exe = "$env:LOCALAPPDATA\Programs\JARVIS\JARVIS.exe"
$user_data = "$env:LOCALAPPDATA\JARVIS"
$sys32 = "C:\Windows\System32"
$sys32_data = "C:\Windows\System32\data"

Write-Host "=========================================================="
Write-Host "TESTING JARVIS PACKAGED EXE FROM C:\Windows\System32"
Write-Host "Executable: $exe"
Write-Host "User Data:  $user_data"
Write-Host "=========================================================="

# 1. Pre-condition check: C:\Windows\System32\data must NOT exist
if (Test-Path $sys32_data) {
    Write-Error "PRE-CHECK FAILED: $sys32_data already exists!"
} else {
    Write-Host "[OK] Pre-check: $sys32_data does NOT exist."
}

# 2. Test Diagnostics from System32
Write-Host "`n[STEP 1] Running diagnostics with WorkingDirectory = $sys32..."
Push-Location $sys32
try {
    $diag_proc = Start-Process -FilePath $exe -ArgumentList "--diagnostics" -WorkingDirectory $sys32 -Wait -PassThru
    Write-Host "Diagnostics Exit Code: $($diag_proc.ExitCode)"
    if ($diag_proc.ExitCode -ne 0) {
        Write-Error "Diagnostics returned non-zero exit code: $($diag_proc.ExitCode)"
    }
} finally {
    Pop-Location
}

# Verify System32\data was NOT created by diagnostics
if (Test-Path $sys32_data) {
    Write-Error "FAILURE: Diagnostics created $sys32_data!"
} else {
    Write-Host "[OK] Diagnostics did NOT create $sys32_data."
}

# 3. Test Normal GUI Launch from System32
Write-Host "`n[STEP 2] Launching normal GUI with WorkingDirectory = $sys32..."
$proc = Start-Process -FilePath $exe -WorkingDirectory $sys32 -PassThru
Start-Sleep -Seconds 5
$proc.Refresh()
$alive = -not $proc.HasExited
$handle = $proc.MainWindowHandle
Write-Host "Process ID:          $($proc.Id)"
Write-Host "Is Alive:            $alive"
Write-Host "Main Window Handle:  $handle"
Write-Host "Exit Code:           $($proc.ExitCode)"

if (-not $alive) {
    Write-Error "FAILURE: Normal GUI exited unexpectedly with code $($proc.ExitCode)!"
}

# Verify System32\data was NOT created by GUI
if (Test-Path $sys32_data) {
    Stop-Process -Id $proc.Id -Force
    Write-Error "FAILURE: Normal GUI created $sys32_data!"
} else {
    Write-Host "[OK] Normal GUI did NOT create $sys32_data."
}

# Verify User Data location exists and contains database
if (Test-Path "$user_data\data\jarvis.db") {
    Write-Host "[OK] Database exists at $user_data\data\jarvis.db."
} else {
    Write-Host "[WARNING] Database not found at $user_data\data\jarvis.db (checking $user_data\data)..."
}

# Clean up process
Stop-Process -Id $proc.Id -Force
Write-Host "Process $($proc.Id) cleanly terminated."

# 4. Test GUI Launch with --show from System32
Write-Host "`n[STEP 3] Launching GUI with --show from System32..."
$proc_show = Start-Process -FilePath $exe -ArgumentList "--show" -WorkingDirectory $sys32 -PassThru
Start-Sleep -Seconds 5
$proc_show.Refresh()
$alive_show = -not $proc_show.HasExited
$handle_show = $proc_show.MainWindowHandle
Write-Host "Process ID:          $($proc_show.Id)"
Write-Host "Is Alive:            $alive_show"
Write-Host "Main Window Handle:  $handle_show"

if (-not $alive_show) {
    Write-Error "FAILURE: --show launch exited unexpectedly!"
}

Stop-Process -Id $proc_show.Id -Force
Write-Host "Process $($proc_show.Id) cleanly terminated."

# Verify System32\data was NOT created
if (Test-Path $sys32_data) {
    Write-Error "FAILURE: $sys32_data was created!"
} else {
    Write-Host "[OK] $sys32_data was NEVER created across all launches."
}

Write-Host "`n=========================================================="
Write-Host "ALL SYSTEM32 PACKAGED EXE LAUNCH TESTS PASSED!"
Write-Host "=========================================================="
