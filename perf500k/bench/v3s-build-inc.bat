@echo off
call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"
set "PATH=C:\Program Files\Microsoft Visual Studio\2022\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja;%PATH%"
cd /d D:\PolyStrata-v3
set LOG=D:\perf500k-v3\build-inc.log
echo BUILD_START=%DATE% %TIME% > "%LOG%"
cmake --build engine/build-v3 --target strata-poly -j 4 >> "%LOG%" 2>&1
set RC=%ERRORLEVEL%
echo BUILD_EXIT=%RC% >> "%LOG%"
echo %RC% > D:\perf500k-v3\build-inc.done
