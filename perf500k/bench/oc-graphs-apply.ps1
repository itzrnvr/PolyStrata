$ProgressPreference='SilentlyContinue'
$utf8 = New-Object System.Text.UTF8Encoding($false)
$asc = New-Object System.Text.ASCIIEncoding
$oc = 'D:\perf500k\oc'

'=== 1. source patch in the worktree D:\PolyStrata-500k ==='
& C:\Python313\python.exe (Join-Path $oc 'patch5_no_cuda_graphs.py') D:\PolyStrata-500k\engine\src\poly 2>&1 | ForEach-Object { "$_" }
"patch exit: $LASTEXITCODE"
Select-String -Path D:\PolyStrata-500k\engine\src\poly\engine.hpp -Pattern 'bool graphs' | ForEach-Object { "engine.hpp:$($_.LineNumber): $($_.Line.Trim().Substring(0, [Math]::Min(120, $_.Line.Trim().Length)))" }
Select-String -Path D:\PolyStrata-500k\engine\src\poly\main.cpp -Pattern '"--graphs"|"--no-graphs"' | ForEach-Object { "main.cpp:$($_.LineNumber): $($_.Line.Trim().Substring(0, [Math]::Min(120, $_.Line.Trim().Length)))" }

'=== 2. notes in every engine folder ==='
$note = [IO.File]::ReadAllText((Join-Path $oc 'NO-CUDA-GRAPHS.md'))
$section = [IO.File]::ReadAllText((Join-Path $oc 'AGENTS-section-cuda-graphs.md'))
$mark = '## CUDA graphs are banned on this machine'
$roots = 'D:\PolyStrata-zha','D:\PolyStrata-500k','D:\PolyStrata-attn','D:\PolyStrata-draft','D:\PolyStrata-loopcd','D:\PolyStrata-merge','D:\PolyStrata-ship','D:\PolyStrata-ship2','D:\PolyStrata-deploy'
foreach ($r in $roots) {
  if (-not (Test-Path $r)) { "$r : folder missing, skipped"; continue }
  [IO.File]::WriteAllText((Join-Path $r 'NO-CUDA-GRAPHS.md'), ($note -replace "`r?`n", "`r`n"), $utf8)
  $af = Join-Path $r 'AGENTS.md'
  if (Test-Path $af) {
    $t = [IO.File]::ReadAllText($af)
    if (-not $t.Contains($mark)) {
      $eol = if ($t.Contains("`r`n")) { "`r`n" } else { "`n" }
      if (-not $t.EndsWith("`n")) { $t += $eol }
      [IO.File]::WriteAllText($af, $t + $eol + ($section -replace "`r?`n", $eol), $utf8)
      "$r : NO-CUDA-GRAPHS.md written; AGENTS.md section appended"
    } else { "$r : NO-CUDA-GRAPHS.md written; AGENTS.md already had the section" }
  } else { "$r : NO-CUDA-GRAPHS.md written (no AGENTS.md in this folder)" }
}

'=== 3. live server config: add --no-graphs ==='
& C:\Python313\python.exe (Join-Path $oc 'oc_cfg_nographs.py') D:\PolyStrata-deploy\config\release.json 2>&1 | ForEach-Object { "$_" }
"config exit: $LASTEXITCODE"

'=== 4. rebuild of the worktree engine, started in the background ==='
$bat = @'
@echo off
call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"
set LOG=D:\perf500k\nographs-build.log
echo START %DATE% %TIME% jobs=4 > "%LOG%"
cmake --build D:\PolyStrata-500k\engine\build-500k --target strata-poly -j 4 >> "%LOG%" 2>&1
set RC=%ERRORLEVEL%
echo BUILD_EXIT=%RC% >> "%LOG%"
echo %RC% > D:\perf500k\nographs-build.done
findstr /C:"BUILD_EXIT" /C:"error LNK" /C:"error C" /C:"ninja: build stopped" "%LOG%"
exit /b %RC%
'@
[IO.File]::WriteAllText('D:\perf500k\build-nographs.bat', (($bat -replace "`r?`n", "`r`n") + "`r`n"), $asc)
if (Test-Path D:\perf500k\nographs-build.done) { Remove-Item D:\perf500k\nographs-build.done -Force }
$cmd = 'cmd.exe /c D:\perf500k\build-nographs.bat > D:\perf500k\nographs-launch.log 2>&1'
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cmd; CurrentDirectory = 'D:\PolyStrata-500k' }
"build launched pid=$($r.ProcessId) return=$($r.ReturnValue) at $(Get-Date -Format 'HH:mm:ss')"
'=== END ==='
