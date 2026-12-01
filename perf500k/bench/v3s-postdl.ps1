param([string]$Model = 'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3.1-IQ3_M.gguf')
$ProgressPreference='SilentlyContinue'
$py = 'C:\Python313\python.exe'; $w = 'D:\perf500k-v3'; $ref = 'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf'
"=== $(Get-Date -Format 'HH:mm:ss') checks on the new file, CPU only, beside the live server ==="
$i = Get-Item $Model
"file: $($i.FullName)  $($i.Length) bytes  written $($i.LastWriteTime.ToString('MM-dd HH:mm:ss'))"
"status file: $(Get-Content "$w\dl\status.txt" -ErrorAction SilentlyContinue)"
$t0 = Get-Date
$p1 = Start-Process -FilePath $py -ArgumentList @("$w\v3s_check_model.py", $Model, $ref, "$w\check-v31.json") -NoNewWindow -PassThru -RedirectStandardOutput "$w\check-v31.out" -RedirectStandardError "$w\check-v31.err"
$p2 = Start-Process -FilePath $py -ArgumentList @("$w\v3s_pages.py", $Model, "$w\pages-v31.json", 'v3.1') -NoNewWindow -PassThru -RedirectStandardOutput "$w\pages-v31.out" -RedirectStandardError "$w\pages-v31.err"
$p1.WaitForExit(); $p2.WaitForExit()
"both checks ended after $([int]((Get-Date) - $t0).TotalSeconds) s (exit $($p1.ExitCode), $($p2.ExitCode))"
"--- against v2.1 IQ3_M ---"
Get-Content "$w\check-v31.out" -ErrorAction SilentlyContinue | ForEach-Object { '  ' + $_.Substring(0, [Math]::Min(220, $_.Length)) }
Get-Content "$w\check-v31.err" -Tail 3 -ErrorAction SilentlyContinue | ForEach-Object { '  err: ' + $_.Substring(0, [Math]::Min(200, $_.Length)) }
"--- pages ---"
Get-Content "$w\pages-v31.out" -ErrorAction SilentlyContinue | Where-Object { $_ -match 'junk pages|first junk|copied from|identical|by layer' } | ForEach-Object { '  ' + $_.Substring(0, [Math]::Min(220, $_.Length)) }
Get-Content "$w\pages-v31.err" -Tail 3 -ErrorAction SilentlyContinue | ForEach-Object { '  err: ' + $_.Substring(0, [Math]::Min(200, $_.Length)) }
"server health: $((Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8080/health -TimeoutSec 5 -ErrorAction SilentlyContinue).Content.Substring(0,70))"
