param([string]$Tag = 'p3', [int]$MaxNew = 128)
$ProgressPreference='SilentlyContinue'
$w = 'D:\perf500k-v3'
function Run($name, $more) {
  if (Test-Path "$w\runs\$name.result.json") { Remove-Item "$w\runs\$name.result.json" -Force }
  $cmd = "cmd.exe /c `"C:\Python313\python.exe $w\v3s_run.py --tag $name --model D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3.1-IQ3_M.gguf --tokens D:\perf500k\fixtures\ids-smoke2k.txt --max-new $MaxNew --modes plain --timeout-min 6 --ac-policy abort-after:3 --out-dir $w\runs $more > $w\runs\$name.console.txt 2>&1`""
  $r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cmd; CurrentDirectory = $w }
  $t0 = Get-Date
  while (-not (Test-Path "$w\runs\$name.result.json") -and ((Get-Date) - $t0).TotalSeconds -lt 420) { Start-Sleep -Seconds 5 }
  $j = Get-Content "$w\runs\$name.result.json" -Raw | ConvertFrom-Json
  $d = $j.runs.plain
  "{0,-8} exit {1} wall {2}s abort '{3}' server {4} :: {5}" -f $name, $d.exit, $d.wall_s, $j.abort, $j.server_restored, (($d.decode_stats -split ' ' | Where-Object { $_ -match 'tok_s|cpu=|swapped' }) -join ' ')
}
Run 'th11a'  '--env STRATA_BELL_THREAD=1 --threads 11'
Run 'th14a'  '--env STRATA_BELL_THREAD=1 --threads 14'
Run 'th15a'  '--env STRATA_BELL_THREAD=1 --threads 15'
Run 'th11b'  '--env STRATA_BELL_THREAD=1 --threads 11'
foreach ($n in 'th11a','th14a','th15a','th11b') { "$n windows: " + ((Get-Content "$w\runs\$n.log" | Where-Object { $_ -match '^decode-window' } | ForEach-Object { ($_ -split ' ' | Where-Object { $_ -match 'tok_s|cpu_ms=|swapped' }) -join ' ' }) -join ' || ') }
"server health: $((Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8080/health -TimeoutSec 5 -ErrorAction SilentlyContinue).Content.Substring(0,80))"
