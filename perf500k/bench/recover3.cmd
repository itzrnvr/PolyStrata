@echo off
echo === device ids ===
pnputil /enum-devices /class Display /deviceids > D:\perf500k\ids.txt 2>&1
type D:\perf500k\ids.txt
echo === restarting every PCI display device ===
for /f "tokens=1,2" %%a in ('findstr /i /r "^PCI\\\\" D:\perf500k\ids.txt') do (
  echo restart %%b
  pnputil /restart-device "%%b" >> D:\perf500k\restart.txt 2>&1
  timeout /t 5 /nobreak >nul
)
echo === nvidia-smi after the restart ===
del D:\perf500k\nv2.txt 2>nul
start "" /b nvidia-smi -L > D:\perf500k\nv2.txt 2>&1
timeout /t 25 /nobreak >nul
taskkill /F /IM nvidia-smi.exe >>nul 2>&1
echo === done ===
