$ProgressPreference='SilentlyContinue'
Remove-Item Env:\STRATA_INK_ZHA -ErrorAction SilentlyContinue
$env:STRATA_DECODE_STATS='1'
$exe='D:\PolyStrata-500k\engine\build-500k\strata-poly.exe'
$sw=[Diagnostics.Stopwatch]::StartNew()
& $exe --model 'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3-IQ3_M.gguf' --tokens '@D:\perf500k\fixtures\ids-smoke2k.txt' --max-new 16 --max-context 524288 --kv q8_0 --attn-requant q5_0 --loop-bf16 --tail-skip 5 --ram-experts-mib -1 --threads 11 --lookup 0 2>&1 | ForEach-Object { $_.ToString() }
"EXIT=$LASTEXITCODE wall=$([math]::Round($sw.Elapsed.TotalSeconds,1))s"
