@echo off
call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"
cd /d D:\perf500k-v3
"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.0\bin\nvcc.exe" -O3 -arch=sm_86 -o v3s_probe.exe v3s_probe.cu > v3s-probe-build.log 2>&1
echo NVCC_EXIT=%ERRORLEVEL% >> v3s-probe-build.log
