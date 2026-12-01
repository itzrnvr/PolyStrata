# Runs after the reboot: restore the deploy, then the oracle arm (the tap capture that used to be zeros).
$ProgressPreference='SilentlyContinue'
Start-Sleep -Seconds 20
Write-Output "=== nvidia-smi after the reboot ==="
& nvidia-smi -L
Write-Output "=== the deploy ==="
& powershell -NoProfile -ExecutionPolicy Bypass -File D:\PolyStrata-deploy\start.ps1 | Select-Object -Last 4
Start-Sleep -Seconds 5
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action status | Select-Object -First 1
