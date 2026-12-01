param([string]$Tag = 'p3', [int]$MaxNew = 128)
$ProgressPreference='SilentlyContinue'
$w = 'D:\perf500k-v3'
function Run($name, $more) {
  if (Test-Path "$w\runs\$name.result.json") { Remove-Item "$w\runs\$name.result.json" -Force }
  $cmd = "cmd.exe /c `"C:\Python313\python.exe $w\v3s_run.py --tag $name --model D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3.1-IQ3_M.gguf --tokens D:\perf500k\fixtures\ids-smoke2k.txt --max-new $MaxNew --modes plain --timeout-min 6 --ac-policy abort-after:3 --out-dir $w\runs $more > $w\runs\$name.console.txt 2>&1`""
  $tc = Get-Date
  while (((Get-Date) - $tc).TotalSeconds -lt 360) { $st = Get-Content D:\FanControl\status.json -Raw -ErrorAction SilentlyContinue; if ($st -match '"temp":(\d+)' -and [int]$Matches[1] -le 72) { break }; Start-Sleep -Seconds 8 }
  $st = Get-Content D:\FanControl\status.json -Raw -ErrorAction SilentlyContinue; $c0 = if ($st -match '"temp":(\d+)') { $Matches[1] } else { '?' }
  $r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cmd; CurrentDirectory = $w }
  $t0 = Get-Date
  while (-not (Test-Path "$w\runs\$name.result.json") -and ((Get-Date) - $t0).TotalSeconds -lt 420) { Start-Sleep -Seconds 5 }
  $j = Get-Content "$w\runs\$name.result.json" -Raw | ConvertFrom-Json
  $d = $j.runs.plain
  "{0,-8} exit {1} wall {2}s cpu {3}C at start, max {4}C abort '{5}' server {6} :: {7}" -f $name, $d.exit, $d.wall_s, $c0, $d.max_cpu_c, $j.abort, $j.server_restored, (($d.decode_stats -split ' ' | Where-Object { $_ -match 'tok_s|cpu=|swapped' }) -join ' ')
}
Run 'v31off1' ''
Run 'v31on1'  '--env STRATA_BELL_THREAD=1'
Run 'v31off2' ''
Run 'v31on2'  '--env STRATA_BELL_THREAD=1'
"diagnostic lines of the thread-on run:"
foreach ($n in 'v31off1','v31on1','v31off2','v31on2') { "$n windows: " + ((Get-Content "$w\runs\$n.log" | Where-Object { $_ -match '^decode-window' } | ForEach-Object { ($_ -split ' ' | Where-Object { $_ -match 'tokens=|tok_s|cpu_ms=|swapped' }) -join ' ' }) -join ' || ') }
"server health: $((Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8080/health -TimeoutSec 5 -ErrorAction SilentlyContinue).Content.Substring(0,90))"
