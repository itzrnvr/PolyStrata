$ProgressPreference='SilentlyContinue'
$w = 'D:\perf500k-v3'
$draft = 'D:\models\inkling-unbound\inkling-dflash2-q4.pack'

function Run($name, $more) {
  if (Test-Path "$w\runs\$name.result.json") { Remove-Item "$w\runs\$name.result.json" -Force }
  $cmd = "cmd.exe /c `"C:\Python313\python.exe $w\v3s_run.py --tag $name --model D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3.1-IQ3_M.gguf --tokens D:\perf500k\fixtures\ids-smoke2k.txt --max-new 64 --modes plain --timeout-min 4 --ac-policy abort-after:3 --out-dir $w\runs $more > $w\runs\$name.console.txt 2>&1`""
  $r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cmd; CurrentDirectory = $w }
  $t0 = Get-Date
  while (-not (Test-Path "$w\runs\$name.result.json") -and ((Get-Date) - $t0).TotalSeconds -lt 240) { Start-Sleep -Seconds 4 }
  $j = Get-Content "$w\runs\$name.result.json" -Raw | ConvertFrom-Json
  $d = $j.runs.plain
  "{0,-10} exit={1} wall={2}s cpu_max={3}C abort='{4}'" -f $name, $d.exit, $d.wall_s, $d.max_cpu_c, $j.abort
}

$common = "--env STRATA_BELL_THREAD=1 --env STRATA_FREEZE_EXPERTS=1 --env STRATA_GPU_EXPERTS=850 --env STRATA_ROUTE_TAIL_SKIP=0"
Run 'zp_plain' "$common"
Run 'zp_off8'  "$common --env STRATA_DF2_HEAD=native --env STRATA_ZHA_MULTI=0 --extra `"--draft-model $draft`""
Run 'zp_on8'   "$common --env STRATA_DF2_HEAD=native --env STRATA_ZHA_MULTI=1 --extra `"--draft-model $draft`""
Run 'zp_on4'   "$common --env STRATA_DF2_HEAD=native --env STRATA_ZHA_MULTI=1 --extra `"--draft-model $draft --window 4`""

& C:\Python313\python.exe -c "import pathlib; w=pathlib.Path(r'D:\perf500k-v3\runs'); [print(f'{a:9s} vs {b:9s}: first_diff={next((i for i,(x,y) in enumerate(zip((w/(a+'.out')).read_text().strip().split(','),(w/(b+'.out')).read_text().strip().split(','))) if x!=y), 64)}/64') for a,b in [('zp_plain','zp_off8'),('zp_plain','zp_on8'),('zp_plain','zp_on4'),('zp_off8','zp_on8'),('zp_off8','zp_on4')]]"
"server health: $((Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8080/health -TimeoutSec 5 -ErrorAction SilentlyContinue).Content.Substring(0,90))"
