$ProgressPreference='SilentlyContinue'
"=== now: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  user=$env:USERNAME ==="
'=== engine, debugger and benchmark processes ==='
Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^strata-poly|^cdb|^procdump|^nvidia-smi' -or ($_.CommandLine -match 'perf500k|PolyStrata' -and $_.Name -notmatch '^sshd|sftp') } | Sort-Object CreationDate | ForEach-Object {
  $c = ($_.CommandLine -replace '\s+',' '); if ($c.Length -gt 170) { $c = $c.Substring(0,170) }
  '{0} pid={1} {2}' -f $_.CreationDate.ToString('MM-dd HH:mm:ss'), $_.ProcessId, $c }
'=== live server ==='
try { $h = (Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8080/health -TimeoutSec 5).Content; "health: $($h.Substring(0, [Math]::Min(260, $h.Length)))" } catch { "health: no answer ($($_.Exception.Message))" }
'=== GPU lock ==='
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action status 2>&1 | ForEach-Object { "$_" } | Select-Object -First 8
'=== GPU and RAM ==='
& nvidia-smi --query-gpu=memory.used,memory.total,temperature.gpu,power.draw,clocks.sm,pstate,utilization.gpu --format=csv,noheader 2>&1
& nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader 2>&1
$os = Get-CimInstance Win32_OperatingSystem
"RAM free $([int]($os.FreePhysicalMemory/1KB)) MiB of $([int]($os.TotalVisibleMemorySize/1KB)) MiB"
(Get-PSDrive D) | ForEach-Object { "D: free $([int]($_.Free/1GB)) GB" }
'=== temperatures and fans (OmenDash feed) ==='
Get-Content D:\FanControl\status.json -Raw -ErrorAction SilentlyContinue
"Windows EC timeouts today: $(@(Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='ACPI'; Id=13; StartTime=(Get-Date).Date} -ErrorAction SilentlyContinue).Count)"
$pc = @(Get-WinEvent -FilterHashtable @{LogName='System'; Id=105; StartTime=(Get-Date).Date} -ErrorAction SilentlyContinue)
"charger power changes today: $($pc.Count)  last: $(($pc | Sort-Object TimeCreated | Select-Object -Last 4 | ForEach-Object { $_.TimeCreated.ToString('HH:mm:ss') }) -join ' ')"
"CPU load now: $([int](Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average) %"
'=== engine worktrees ==='
git -C D:\PolyStrata-zha worktree list 2>&1 | ForEach-Object { "$_" }
"--- D:\PolyStrata-500k ---"
"branch: $(git -C D:\PolyStrata-500k branch --show-current)  HEAD: $(git -C D:\PolyStrata-500k log --oneline -1)"
git -C D:\PolyStrata-500k status --short 2>&1 | Select-Object -First 30 | ForEach-Object { "  $_" }
$exe = Get-Item D:\PolyStrata-500k\engine\build-500k\strata-poly.exe
"exe: $($exe.LastWriteTime.ToString('MM-dd HH:mm:ss')) $($exe.Length) bytes sha256=$((Get-FileHash $exe.FullName -Algorithm SHA256).Hash.Substring(0,8))"
'=== newest files: what was written lately ==='
"--- D:\perf500k (top level) ---"
Get-ChildItem D:\perf500k -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 6 | ForEach-Object { "$($_.LastWriteTime.ToString('MM-dd HH:mm:ss')) $($_.Name)" }
"--- D:\perf500k\oc ---"
Get-ChildItem D:\perf500k\oc -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 6 | ForEach-Object { "$($_.LastWriteTime.ToString('MM-dd HH:mm:ss')) $($_.Name)" }
"--- D:\PolyStrata-500k source, newest 5 ---"
Get-ChildItem D:\PolyStrata-500k\engine\src -Recurse -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 5 | ForEach-Object { "$($_.LastWriteTime.ToString('MM-dd HH:mm:ss')) $($_.FullName.Substring(22))" }
"--- D:\perf500k\runs, newest 6 ---"
Get-ChildItem D:\perf500k\runs -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 6 | ForEach-Object { "$($_.LastWriteTime.ToString('MM-dd HH:mm:ss')) $($_.Length) $($_.Name)" }
'=== the v3 file and the debugger ==='
Get-ChildItem D:\models\inkling-unbound -File | ForEach-Object { "$($_.LastWriteTime.ToString('MM-dd HH:mm')) $([math]::Round($_.Length/1GB,2)) GB $($_.Name)" }
foreach ($p in 'C:\Program Files (x86)\Windows Kits\10\Debuggers\x64\cdb.exe','C:\Program Files\Windows Kits\10\Debuggers\x64\cdb.exe') { if (Test-Path $p) { "debugger: $p" } }
Get-ChildItem 'C:\Program Files (x86)\Windows Kits\10\Debuggers' -Recurse -Filter cdb.exe -ErrorAction SilentlyContinue | Select-Object -First 2 | ForEach-Object { "debugger: $($_.FullName)" }
"python: $((& C:\Python313\python.exe --version 2>&1) -join '')"
'=== END ==='
