$ProgressPreference='SilentlyContinue'
$env:STRATA_INK_ZHA='D:\PolyStrata-deploy\zha\inkling-2-mini-refs-c64-r4.bin'
$env:STRATA_DECODE_STATS='1'
$exe='D:\PolyStrata-500k\engine\build-500k\strata-poly.exe'
"--- exists: $(Test-Path $exe)"
"--- --help ---"
& $exe --help 2>&1 | Select-Object -First 12
"--- direct run, 16 tokens ---"
$sw=[Diagnostics.Stopwatch]::StartNew()
& $exe --model 'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ2_M.gguf' --tokens '@D:\perf500k\smoke\ids2k.txt' --max-new 16 --max-context 524288 --kv q8_0 --attn-requant q5_0 --loop-bf16 --tail-skip 5 --ram-experts-mib -1 --threads 11 --lookup 0 2>&1 | Select-Object -Last 25
"exit=$LASTEXITCODE wall=$([math]::Round($sw.Elapsed.TotalSeconds,1))s"
