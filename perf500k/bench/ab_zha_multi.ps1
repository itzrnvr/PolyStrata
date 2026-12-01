$ProgressPreference='SilentlyContinue'
$w = 'D:\perf500k-v3'
$draft = 'D:\models\inkling-unbound\inkling-dflash2-q4.pack'

function Run($name, $maxNew, $more) {
  if (Test-Path "$w\runs\$name.result.json") { Remove-Item "$w\runs\$name.result.json" -Force }
  $cmd = "cmd.exe /c `"C:\Python313\python.exe $w\v3s_run.py --tag $name --model D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3.1-IQ3_M.gguf --tokens D:\perf500k\fixtures\ids-smoke2k.txt --max-new $maxNew --modes plain --timeout-min 5 --ac-policy abort-after:3 --out-dir $w\runs $more > $w\runs\$name.console.txt 2>&1`""
  $tc = Get-Date
  while (((Get-Date) - $tc).TotalSeconds -lt 360) {
    $st = Get-Content D:\FanControl\status.json -Raw -ErrorAction SilentlyContinue
    if ($st -match '"temp":(\d+)' -and [int]$Matches[1] -le 72) { break }
    Start-Sleep -Seconds 6
  }
  $st = Get-Content D:\FanControl\status.json -Raw -ErrorAction SilentlyContinue
  $c0 = if ($st -match '"temp":(\d+)') { $Matches[1] } else { '?' }
  $r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cmd; CurrentDirectory = $w }
  $t0 = Get-Date
  while (-not (Test-Path "$w\runs\$name.result.json") -and ((Get-Date) - $t0).TotalSeconds -lt 360) { Start-Sleep -Seconds 5 }
  $j = Get-Content "$w\runs\$name.result.json" -Raw | ConvertFrom-Json
  $d = $j.runs.plain
  $log = Get-Content "$w\runs\$name.log" -ErrorAction SilentlyContinue
  $vram = ($log | Where-Object { $_ -match 'routed experts in VRAM|drafter .* VRAM' } | Select-Object -First 2) -join ' | '
  $sum = ($log | Where-Object { $_ -match '^prompt .* generated ' } | Select-Object -Last 1)
  "{0,-8} exit {1} wall {2}s cpu {3}->{4}C abort '{5}' :: {6}" -f $name, $d.exit, $d.wall_s, $c0, $d.max_cpu_c, $j.abort, $sum
  "   VRAM: $vram"
}

Run 'zm_dbg'   32  "--env STRATA_BELL_THREAD=1 --env STRATA_DF2_HEAD=native --env STRATA_ZHA_DEBUG=1 --env STRATA_ZHA_MULTI=1 --extra `"--draft-model $draft`""
"--- zm_dbg ZHA-PATH sample ---"
Get-Content "$w\runs\zm_dbg.log" -ErrorAction SilentlyContinue | Where-Object { $_ -match 'ZHA-PATH|ZHA-TRAP|ZHA-FAULT|widen' } | Select-Object -First 10

Run 'zm_off'   256 "--env STRATA_BELL_THREAD=1 --env STRATA_DF2_HEAD=native --env STRATA_ZHA_MULTI=0 --extra `"--draft-model $draft`""
Run 'zm_on'    256 "--env STRATA_BELL_THREAD=1 --env STRATA_DF2_HEAD=native --env STRATA_ZHA_MULTI=1 --extra `"--draft-model $draft`""
Run 'zm_on4'   256 "--env STRATA_BELL_THREAD=1 --env STRATA_DF2_HEAD=native --env STRATA_ZHA_MULTI=1 --extra `"--draft-model $draft --window 4`""
Run 'zm_plain' 256 "--env STRATA_BELL_THREAD=1"

"--- token output check (first 200 chars of each) ---"
foreach ($n in 'zm_off','zm_on','zm_on4','zm_plain') {
  $o = Get-Content "$w\runs\$n.out" -Raw -ErrorAction SilentlyContinue
  if ($o) { $o = ($o -replace '\r?\n', ' '); "$n : $($o.Substring(0, [Math]::Min(180, $o.Length)))" }
}
"server health: $((Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8080/health -TimeoutSec 5 -ErrorAction SilentlyContinue).Content.Substring(0,90))"
