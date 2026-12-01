@echo off
echo CMD_ALIVE > D:\perf500k\cmd-alive.txt
del D:\perf500k\nv.txt 2>nul
start "" /b nvidia-smi -L > D:\perf500k\nv.txt 2>&1
timeout /t 25 /nobreak >nul
taskkill /F /IM nvidia-smi.exe >> D:\perf500k\nv.txt 2>&1
echo === after 25s ===
