$target = "$env:LOCALAPPDATA\Programs\JARVIS\JARVIS.exe"
Write-Host "Target: $target"
$proc = Start-Process -FilePath $target -ArgumentList "--show" -PassThru
Start-Sleep -Seconds 4
$proc.Refresh()
$alive = -not $proc.HasExited
$handle = $proc.MainWindowHandle
$title = $proc.MainWindowTitle
Write-Host "Process ID: $($proc.Id)"
Write-Host "Is Alive: $alive"
Write-Host "Main Window Handle: $handle"
Write-Host "Main Window Title: '$title'"

# Clean up process
if ($alive) {
    Write-Host "Application successfully started with --show and is active!"
    Stop-Process -Id $proc.Id -Force
    Write-Host "Process stopped cleanly."
} else {
    Write-Host "Process exited with code: $($proc.ExitCode)"
}
