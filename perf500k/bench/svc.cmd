@echo off
echo === nvidia-ish services ===
sc query state= all | findstr /i "SERVICE_NAME" | findstr /i "nvidia nv display container"
echo === driver services ===
sc query type= driver | findstr /i "SERVICE_NAME" | findstr /i "nvidia nv"
echo === end ===
