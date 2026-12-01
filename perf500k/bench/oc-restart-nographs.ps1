$ProgressPreference='SilentlyContinue'
'=== stop ==='
& powershell -NoProfile -ExecutionPolicy Bypass -File D:\PolyStrata-deploy\stop.ps1 2>&1 | Select-Object -Last 4 | ForEach-Object { "$_" }
Start-Sleep -Seconds 3
'=== start ==='
$t0 = Get-Date
& powershell -NoProfile -ExecutionPolicy Bypass -File D:\PolyStrata-deploy\start.ps1 2>&1 | Select-Object -Last 6 | ForEach-Object { "$_" }
"start.ps1 returned after $([int]((Get-Date) - $t0).TotalSeconds)s"
'=== health ==='
$health = ''
for ($i = 1; $i -le 30; $i++) { Start-Sleep -Seconds 6; try { $health = (Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8080/health -TimeoutSec 4).Content } catch { $health = '' }; if ($health -match 'loaded\W*true') { break } }
"health after ~$($i*6)s: $health"
'=== engine command line ==='
$cl = (Get-CimInstance Win32_Process -Filter "Name='strata-poly.exe'" | Select-Object -First 1).CommandLine
"has --no-graphs: $($cl -match '--no-graphs')"
($cl -split ' --') | ForEach-Object { "  --" + $_.Substring(0, [Math]::Min(64, $_.Length)) } | Select-Object -First 13
'=== generation test (8 tokens) ==='
$key = (Get-Content D:\PolyStrata-deploy\api-key.txt -Raw).Trim()
try {
  $t1 = Get-Date
  $r = Invoke-WebRequest -UseBasicParsing -Method POST -Uri http://127.0.0.1:8080/v1/chat/completions -Headers @{ Authorization = "Bearer $key" } -ContentType 'application/json' -Body '{"messages":[{"role":"user","content":"Reply with the single word: hello"}],"max_tokens":8,"stream":false}' -TimeoutSec 120
  $j = $r.Content | ConvertFrom-Json
  "status $($r.StatusCode) in $([int]((Get-Date) - $t1).TotalMilliseconds) ms; finish=$($j.choices[0].finish_reason)"
} catch { "generation test failed: $($_.Exception.Message)" }
'=== engine log: lines about graphs (last 3) ==='
Select-String -Path D:\PolyStrata-deploy\logs\engine.log -Pattern 'graph' -ErrorAction SilentlyContinue | Select-Object -Last 3 | ForEach-Object { $_.Line.Substring(0, [Math]::Min(190, $_.Line.Length)) }
'=== build status ==='
if (Test-Path D:\perf500k\nographs-build.done) { "build exit: $(Get-Content D:\perf500k\nographs-build.done)" } else { 'build: still running' }
Get-Content D:\perf500k\nographs-build.log -Tail 3 -ErrorAction SilentlyContinue | ForEach-Object { $_.Substring(0, [Math]::Min(150, $_.Length)) }
'=== END ==='
