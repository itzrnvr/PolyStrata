$ProgressPreference='SilentlyContinue'
& C:\Python313\python.exe D:\perf500k\dumptypes.py
'--- the deploy engine (unpatched 37e10d8) on v3, no ZHA, 8 tokens ---'
Remove-Item Env:\STRATA_INK_ZHA -ErrorAction SilentlyContinue
& 'D:\PolyStrata-deploy\engine\strata-poly.exe' --model 'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3-IQ3_M.gguf' --tokens '@D:\perf500k\fixtures\ids-smoke2k.txt' --max-new 8 --max-context 524288 --kv q8_0 --attn-requant q5_0 --loop-bf16 --tail-skip 5 --ram-experts-mib -1 --threads 11 --lookup 0 2>&1 | Select-Object -Last 6
"DEPLOY_ENGINE_EXIT=$LASTEXITCODE"
