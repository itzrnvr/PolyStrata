@echo off
echo === processes ===
wmic process where "name='strata-poly.exe' or name='python.exe' or name='powershell.exe'" get name,processid,workingSetSize /format:csv 2>nul | findstr /v "^$" | findstr /v "Node"
echo === wmi probe ===
wmic path Win32_OperatingSystem get FreePhysicalMemory /value 2>nul
echo === gpu ===
nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader
echo === disk ===
wmic logicaldisk where "DeviceID='D:'" get FreeSpace,Size /value 2>nul
