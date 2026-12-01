$ProgressPreference='SilentlyContinue'
$py = 'C:\Python313\python.exe'
$src = 'D:\PolyStrata-v3\engine\src\poly'
'=== 1. worktree on a new branch at the same commit ==='
if (Test-Path D:\PolyStrata-v3) { 'D:\PolyStrata-v3 already exists' } else { git -C D:\PolyStrata-zha worktree add -b perf/v3-speed D:\PolyStrata-v3 37e10d8 2>&1 | ForEach-Object { "$_" } }
"branch: $(git -C D:\PolyStrata-v3 branch --show-current)  HEAD: $(git -C D:\PolyStrata-v3 log --oneline -1)"
'=== 2. opt-in patches ==='
& $py D:\perf500k-v3\patches\patch1_decode_stats.py "$src\main.cpp" 2>&1 | ForEach-Object { "patch1: $_" }
& $py D:\perf500k-v3\patches\patch2_route_trace.py $src 2>&1 | ForEach-Object { "patch2: $_" }
& $py D:\perf500k-v3\patches\patch3_zha_time.py "$src\inkling2_zha.cu" 2>&1 | ForEach-Object { "patch3: $_" }
& $py D:\perf500k-v3\patches\patch5_no_cuda_graphs.py $src 2>&1 | ForEach-Object { "patch5: $_" }
git -C D:\PolyStrata-v3 status --short | ForEach-Object { "  $_" }
'=== 3. against the 500k worktree (which also has the oracle-tap patch): differing lines per file ==='
foreach ($f in 'main.cpp','engine.cpp','engine.hpp','inkling2.cpp','inkling2.hpp','inkling2_zha.cu') {
  $a = Get-Content "D:\PolyStrata-v3\engine\src\poly\$f"; $b = Get-Content "D:\PolyStrata-500k\engine\src\poly\$f"
  $d = Compare-Object $a $b
  $tap = @($d | Where-Object { $_.InputObject -match 'ORACLE_TAP|oracle|tap' }).Count
  "{0,-18} lines only in 500k: {1,4}  only in v3: {2,3}  of which about the tap: {3}" -f $f, @($d | Where-Object { $_.SideIndicator -eq '=>' }).Count, @($d | Where-Object { $_.SideIndicator -eq '<=' }).Count, $tap
}
'=== 4. build script and start ==='
$bat = @'
@echo off
call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"
set "PATH=C:\Program Files\Microsoft Visual Studio\2022\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja;%PATH%"
cd /d D:\PolyStrata-v3
set LOG=D:\perf500k-v3\build-v3.log
echo BUILD_START=%DATE% %TIME% > "%LOG%"
cmake -S engine -B engine/build-v3 -G Ninja "-DCMAKE_CUDA_COMPILER=C:/Program Files/NVIDIA GPU Computing Toolkit/CUDA/v13.0/bin/nvcc.exe" -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=86 -DSTRATA_ENABLE_CUDA=ON -DSTRATA_BUILD_POLY=ON -DSTRATA_BUILD_TESTS=ON >> "%LOG%" 2>&1
set RC=%ERRORLEVEL%
if not "%RC%"=="0" goto done
cmake --build engine/build-v3 --target strata-poly -j 4 >> "%LOG%" 2>&1
set RC=%ERRORLEVEL%
:done
echo BUILD_EXIT=%RC% >> "%LOG%"
echo BUILD_END=%DATE% %TIME% >> "%LOG%"
echo %RC% > D:\perf500k-v3\build-v3.done
'@
[IO.File]::WriteAllText('D:\perf500k-v3\build-v3.bat', (($bat -replace "`r?`n", "`r`n") + "`r`n"), (New-Object System.Text.ASCIIEncoding))
if (Test-Path D:\perf500k-v3\build-v3.done) { Remove-Item D:\perf500k-v3\build-v3.done -Force }
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = 'cmd.exe /c D:\perf500k-v3\build-v3.bat > D:\perf500k-v3\build-v3-launch.log 2>&1'; CurrentDirectory = 'D:\PolyStrata-v3' }
"build started at $(Get-Date -Format 'HH:mm:ss'), pid=$($r.ProcessId) return=$($r.ReturnValue)"
Start-Sleep -Seconds 25
Get-Content D:\perf500k-v3\build-v3.log -Tail 4 | ForEach-Object { $_.Substring(0, [Math]::Min(170, $_.Length)) }
'=== END ==='
