@echo off
echo === restarting the NVIDIA GPU ===
pnputil /restart-device "PCI\VEN_10DE&DEV_24A0&SUBSYS_8A44103C&REV_A1\4&36b81a6e&0&0009" > D:\perf500k\rst.txt 2>&1
type D:\perf500k\rst.txt
timeout /t 10 /nobreak >nul
echo === nvidia-smi ===
del D:\perf500k\nv3.txt 2>nul
start "" /b nvidia-smi -L > D:\perf500k\nv3.txt 2>&1
timeout /t 30 /nobreak >nul
taskkill /F /IM nvidia-smi.exe >>nul 2>&1
echo === end ===
