@echo off
del D:\perf500k\ps.txt 2>nul
start "" /b powershell -NoProfile -Command "Write-Output PS_OK > D:\perf500k\ps.txt"
timeout /t 20 /nobreak >nul
taskkill /F /IM powershell.exe >>nul 2>&1
echo === powershell probe done ===
echo === display devices ===
pnputil /enum-devices /class Display > D:\perf500k\dev.txt 2>&1
echo === gpu service ===
net stop nvsvc /y >> D:\perf500k\dev.txt 2>&1
timeout /t 3 /nobreak >nul
net start nvsvc >> D:\perf500k\dev.txt 2>&1
echo === restarting the display device ===
for /f "tokens=2" %%i in ('pnputil /enum-devices /class Display /deviceids ^| findstr /i "PCI"') do (
  echo restarting %%i
  pnputil /restart-device "%%i" >> D:\perf500k\dev.txt 2>&1
)
echo === done ===
