$ProgressPreference='SilentlyContinue'
$exe = 'D:\PolyStrata-500k\engine\build-500k\strata-poly.exe'
$h = (Get-FileHash $exe -Algorithm SHA256).Hash
"EXE_SHA256 $h"
"EXE_BYTES $((Get-Item $exe).Length)"
"--- git status of the worktree ---"
git -C D:\PolyStrata-500k status --short --branch
"--- git rev-parse HEAD ---"
git -C D:\PolyStrata-500k rev-parse HEAD
"--- build log head/tail ---"
Get-Content D:\perf500k\baseline-build.log -TotalCount 6
Get-Content D:\perf500k\baseline-build.log -Tail 3
"--- warnings count ---"
(Select-String -Path D:\perf500k\baseline-build.log -Pattern 'warning' | Measure-Object).Count
"--- toolchain ---"
& 'C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.0\bin\nvcc.exe' --version | Select-Object -Last 2
