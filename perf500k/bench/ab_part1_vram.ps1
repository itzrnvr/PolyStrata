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
  $vram = ($log | Where-Object { $_ -match 'routed experts in VRAM|drafter .* MiB of VRAM|selector codebooks:' } | Select-Object -First 3) -join ' | '
  $sum = ($log | Where-Object { $_ -match '^prompt .* generated ' } | Select-Object -Last 1)
  $ds = ($log | Where-Object { $_ -match '^decode-stats ' } | Select-Object -Last 1)
  "{0,-9} exit {1} wall {2}s cpu {3}->{4}C abort '{5}' :: {6}" -f $name, $d.exit, $d.wall_s, $c0, $d.max_cpu_c, $j.abort, $sum
  "   VRAM: $vram"
  "   STAT: $ds"
}

Run 'p1_base'  512 "--env STRATA_BELL_THREAD=1 --env STRATA_DF2_HEAD=native --env STRATA_DF2_HOST_CB=0 --env STRATA_DF2_KV_BF16=0 --extra `"--draft-model $draft`""
Run 'p1_df2'   512 "--env STRATA_BELL_THREAD=1 --env STRATA_DF2_HEAD=native --env STRATA_DF2_HOST_CB=1 --env STRATA_DF2_KV_BF16=1 --extra `"--draft-model $draft`""
Run 'p1_full'  512 "--env STRATA_BELL_THREAD=1 --env STRATA_DF2_HEAD=native --env STRATA_DF2_HOST_CB=1 --env STRATA_DF2_KV_BF16=1 --env STRATA_INK_ZHA_POOL=320 --extra `"--draft-model $draft --vram-reserve-mib 96`""
Run 'p1_plain' 512 "--env STRATA_BELL_THREAD=1"

& C:\Python313\python.exe -c "import pathlib; w=pathlib.Path(r'D:\perf500k-v3\runs'); [print(f'{a:9s} vs {b:9s}: first_diff={next((i for i,(x,y) in enumerate(zip((w/(a+'.out')).read_text().strip().split(','),(w/(b+'.out')).read_text().strip().split(','))) if x!=y), 512)}/512') for a,b in [('p1_base','p1_df2'),('p1_plain','p1_full')]]"
"server health: $((Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8080/health -TimeoutSec 5 -ErrorAction SilentlyContinue).Content.Substring(0,90))"
