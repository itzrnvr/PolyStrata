$ProgressPreference='SilentlyContinue'
'=== config\release.json ==='
Get-Content D:\PolyStrata-deploy\config\release.json | ForEach-Object { $_.Substring(0, [Math]::Min(220, $_.Length)) }
'=== serve: where the engine command line is built ==='
Select-String -Path D:\PolyStrata-deploy\serve\server.py,D:\PolyStrata-deploy\serve\server_parts\*.py -Pattern 'no-graphs|extra_args|engine_args|"args"|args \+=|args\.extend|\.append\("--' -ErrorAction SilentlyContinue | Select-Object -First 16 | ForEach-Object { "$($_.Filename):$($_.LineNumber): $($_.Line.Trim().Substring(0, [Math]::Min(160, $_.Line.Trim().Length)))" }
'=== engine process command line (full) ==='
(Get-CimInstance Win32_Process -Filter "Name='strata-poly.exe'" | Select-Object -First 1).CommandLine
'=== zcode folders on the PC ==='
foreach ($p in (Join-Path $env:USERPROFILE '.zcode'), (Join-Path $env:APPDATA 'zcode'), (Join-Path $env:LOCALAPPDATA 'zcode')) { if (Test-Path $p) { "$p : present, $(@(Get-ChildItem $p -Force -ErrorAction SilentlyContinue).Count) entries: $((Get-ChildItem $p -Force -ErrorAction SilentlyContinue | Select-Object -First 12 | ForEach-Object Name) -join ', ')" } else { "$p : not present" } }
'=== END ==='
