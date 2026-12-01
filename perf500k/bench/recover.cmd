@echo off
echo === kill hung nvidia-smi ===
taskkill /F /IM nvidia-smi.exe 2>&1 | findstr /i "process terminated no tasks" 
echo === count nvidia-smi now ===
tasklist /FI "IMAGENAME eq nvidia-smi.exe" /NH 2>&1 | find /c "nvidia-smi.exe"
echo === powercfg / gpu devices present? ===
powershell -NoProfile -Command "Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name" 2>&1
echo === done ===
