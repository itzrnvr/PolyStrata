$ProgressPreference='SilentlyContinue'
'=== NVIDIA tooling ==='
foreach ($d in 'C:\Program Files\NVIDIA Corporation','C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.0','C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.0\bin','C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.0\extras') {
  if (Test-Path $d) { "--- $d"; Get-ChildItem $d -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'Nsight|nsys|ncu|Compute|Systems|extras|nvprof' } | ForEach-Object { '    ' + $_.Name } } else { "--- $d : not present" }
}
$n = @(Get-ChildItem 'C:\Program Files\NVIDIA Corporation','C:\Program Files\NVIDIA GPU Computing Toolkit' -Recurse -Include nsys.exe,ncu.exe -ErrorAction SilentlyContinue)
if ($n.Count) { $n | ForEach-Object { "found: $($_.FullName)  version $($_.VersionInfo.ProductVersion)" } } else { 'nsys.exe and ncu.exe: not found' }
'=== processor and memory ==='
Get-CimInstance Win32_Processor | Select-Object -First 1 | ForEach-Object { "CPU: $($_.Name.Trim()); cores $($_.NumberOfCores), logical $($_.NumberOfLogicalProcessors), max clock $($_.MaxClockSpeed) MHz" }
Get-CimInstance Win32_PhysicalMemory | ForEach-Object { "RAM stick: $([int]($_.Capacity/1GB)) GB at $($_.ConfiguredClockSpeed) MT/s ($($_.SMBIOSMemoryType))" }
'=== build ==='
"=== $(Get-Date -Format 'HH:mm:ss') build ==="
$l = Get-Content D:\perf500k-v3\build-v3.log
$steps = @($l | Where-Object { $_ -match '^\[\d+/\d+\]' })
if ($steps.Count) { "last step: $($steps[-1].Substring(0, [Math]::Min(140, $steps[-1].Length)))" }
$done = @($l | Where-Object { $_ -match '^BUILD_EXIT|^BUILD_END' })
if ($done.Count) { $done | ForEach-Object { $_ } } else { "compiler processes running: $(@(Get-Process -Name nvcc,cl,cicc,ptxas,ninja -ErrorAction SilentlyContinue).Count)" }
"exe present: $(Test-Path D:\PolyStrata-v3\engine\build-v3\strata-poly.exe)"
"CPU temp now: $((Get-Content D:\FanControl\status.json -Raw))"
'=== END ==='
