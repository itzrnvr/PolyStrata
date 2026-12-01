@echo off
del D:\perf500k\nvres.txt 2>nul
powershell -NoProfile -ExecutionPolicy Bypass -File D:\perf500k\nvprobe.ps1
