@echo off
echo === nvidia-smi ===
timeout /t 20 /nobreak >nul
nvidia-smi -L
echo rc=%errorlevel%
echo === tasklist ===
timeout /t 20 /nobreak >nul
tasklist /NH | find /c "strata-poly"
echo === powershell no-cim ===
timeout /t 20 /nobreak >nul
powershell -NoProfile -Command "Write-Output PS_OK"
echo === powershell get-process ===
timeout /t 25 /nobreak >nul
powershell -NoProfile -Command "Write-Output (@(Get-Process strata-poly -ErrorAction SilentlyContinue).Count)"
echo === powershell get-ciminstance ===
timeout /t 30 /nobreak >nul
powershell -NoProfile -Command "Write-Output (@(Get-CimInstance Win32_Process -Filter \"Name='strata-poly.exe'\").Count)"
echo === done ===
