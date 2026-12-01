$ProgressPreference='SilentlyContinue'
"=== $(Get-Date -Format 'HH:mm:ss')  background scans ==="
foreach ($t in 'iq2m','v21iq3m','mxfp4') { $l = "D:\perf500k-v3\scan-$t.log"; if (Test-Path $l) { "--- $t"; Get-Content $l | Where-Object { $_ -match 'junk pages|first junk|junk pages that|Traceback|Error' } | Select-Object -First 5 | ForEach-Object { '   ' + $_.Substring(0, [Math]::Min(210, $_.Length)) } } else { "--- $t : no log yet" } }
"--- scan processes still running: $(@(Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -match 'v3s_pages' }).Count)"
'=== sizes on D: ==='
foreach ($d in 'D:\PolyStrata-500k\engine\build-500k','D:\PolyStrata-500k\engine\src','D:\PolyStrata-500k\.git') { if (Test-Path $d) { $s = (Get-ChildItem $d -Recurse -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum; "{0}  {1:N2} GB" -f $d, ($s/1GB) } }
"D: free: {0:N1} GB" -f ((Get-PSDrive D).Free/1GB)
'=== machine state ==='
Get-Content D:\FanControl\status.json -Raw
$os = Get-CimInstance Win32_OperatingSystem
"RAM free $([int]($os.FreePhysicalMemory/1KB)) MiB; CPU load $([int](Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average) %"
"charger power changes today: $(@(Get-WinEvent -FilterHashtable @{LogName='System'; Id=105; StartTime=(Get-Date).Date} -ErrorAction SilentlyContinue).Count)"
'=== git: is the commit present, any branch name taken ==='
git -C D:\PolyStrata-zha branch --list 'perf/*' 2>&1 | ForEach-Object { "branch: $_" }
"worktree folder D:\PolyStrata-v3 exists: $(Test-Path D:\PolyStrata-v3)"
'=== END ==='
