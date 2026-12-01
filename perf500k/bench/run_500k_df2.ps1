$ProgressPreference='SilentlyContinue'
$w = 'D:\perf500k-v3'
$draft = 'D:\models\inkling-unbound\inkling-dflash2-q4.pack'
$name = 'df500k_prose'

if (Test-Path "$w\runs\$name.result.json") { Remove-Item "$w\runs\$name.result.json" -Force }
$tc = Get-Date
while (((Get-Date) - $tc).TotalSeconds -lt 300) {
  $st = Get-Content D:\FanControl\status.json -Raw -ErrorAction SilentlyContinue
  if ($st -match '"temp":(\d+)' -and [int]$Matches[1] -le 72) { break }
  Start-Sleep -Seconds 6
}
$st = Get-Content D:\FanControl\status.json -Raw -ErrorAction SilentlyContinue
$c0 = if ($st -match '"temp":(\d+)') { $Matches[1] } else { '?' }

$more = "--env STRATA_BELL_THREAD=1 --env STRATA_DF2_HEAD=native --env STRATA_INK_ZHA_POOL=320 --extra `"--draft-model $draft --vram-reserve-mib 96`""
$cmd = "cmd.exe /c `"C:\Python313\python.exe $w\v3s_run.py --tag $name --model D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3.1-IQ3_M.gguf --tokens D:\perf500k\fixtures\prompt500k-prose.txt --max-new 2048 --modes plain --timeout-min 21 --cpu-max 88 --gpu-max 83 --ac-policy abort-after:3 --out-dir $w\runs $more > $w\runs\$name.console.txt 2>&1`""
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cmd; CurrentDirectory = $w }
"started $name at $(Get-Date -Format 'HH:mm:ss') cpu_start=${c0}C create=$($r.ReturnValue)"

$t0 = Get-Date
while (-not (Test-Path "$w\runs\$name.result.json") -and ((Get-Date) - $t0).TotalSeconds -lt 1500) { Start-Sleep -Seconds 10 }
if (-not (Test-Path "$w\runs\$name.result.json")) {
  "TIMEOUT waiting for result.json after $([int]((Get-Date) - $t0).TotalSeconds)s"
  Get-Content "$w\runs\$name.progress.txt" -Tail 15 -ErrorAction SilentlyContinue
  exit 1
}
$j = Get-Content "$w\runs\$name.result.json" -Raw | ConvertFrom-Json
$d = $j.runs.plain
$log = Get-Content "$w\runs\$name.log" -ErrorAction SilentlyContinue
"RESULT exit=$($d.exit) wall=$($d.wall_s)s cpu=${c0}->max $($d.max_cpu_c)C gpu_max=$($d.max_gpu_c)C ram_min=$($d.min_ram_free_mib)MiB sm_med=$($d.sm_mhz_median)MHz ac_flaps=$($d.charger_changes) abort='$($j.abort)' server=$($j.server_restored)"
"VRAM: " + (($log | Where-Object { $_ -match 'routed experts in VRAM|ZHA index:|selector codebooks:' } | Select-Object -First 4) -join ' | ')
"SUMMARY: " + ($log | Where-Object { $_ -match '^prompt .* generated ' } | Select-Object -Last 1)
"DECODE: " + ($log | Where-Object { $_ -match '^decode-stats ' } | Select-Object -Last 1)
"WINDOWS:"
$log | Where-Object { $_ -match '^decode-window' } | ForEach-Object { "  $_" }
if (Test-Path "$w\runs\$name.out") {
  & C:\Python313\python.exe -c "import pathlib; t=pathlib.Path(r'D:\perf500k-v3\runs\df500k_prose.out').read_text().strip().split(','); print('TOKENS total:', len(t), 'distinct:', len(set(t)), 'w1:', len(set(t[:512])), 'w2:', len(set(t[512:1024])), 'w3:', len(set(t[1024:1536])), 'w4:', len(set(t[1536:2048])))"
}
"server health: $((Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8080/health -TimeoutSec 5 -ErrorAction SilentlyContinue).Content.Substring(0,90))"
