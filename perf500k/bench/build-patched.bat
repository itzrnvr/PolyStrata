@echo off
REM The instrumented build: the baseline sources plus patch 1 (decode-only stats).
call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"
set LOG=D:\perf500k\patched-build.log
echo START %DATE% %TIME% jobs=4 > "%LOG%"
cmake --build D:\PolyStrata-500k\engine\build-500k --target strata-poly -j 4 >> "%LOG%" 2>&1
set RC=%ERRORLEVEL%
echo BUILD_EXIT=%RC% >> "%LOG%"
echo %RC% > D:\perf500k\patched-build.done
findstr /C:"BUILD_EXIT" /C:"error LNK" /C:"error C" /C:"ninja: build stopped" "%LOG%"
exit /b %RC%
