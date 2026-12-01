@echo off
echo === whoami ===
whoami
echo === stopping winmgmt ===
net stop winmgmt /y
timeout /t 3 /nobreak
echo === starting winmgmt ===
net start winmgmt
timeout /t 5 /nobreak
echo === wmi probe ===
wmic path Win32_OperatingSystem get FreePhysicalMemory /value
