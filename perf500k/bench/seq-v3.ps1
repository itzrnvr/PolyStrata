$ProgressPreference='SilentlyContinue'
$exe='D:\PolyStrata-500k\engine\build-500k\strata-poly.exe'
$model='D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3-IQ3_M.gguf'
$prof='D:\perf500k\profiles\expert-profile-frozen.txt'
$fx='D:\perf500k\fixtures'
$outDir='D:\perf500k\runs'
Remove-Item (Join-Path $outDir 'seq-v3.done') -Force -ErrorAction SilentlyContinue
# 1. readiness: expert tensor types, slot bytes, natural resident count, RAM headroom
& 'D:\perf500k\run-arm.ps1' -Exe $exe -Model $model -Tokens (Join-Path $fx 'ids-smoke2k.txt') -MaxNew 512 -Tag 'v3-smoke2k' -TimeoutMin 20 -Profile $prof
# 2. the 128K ladder, frozen and natural
& 'D:\perf500k\run-arm.ps1' -Exe $exe -Model $model -Tokens (Join-Path $fx 'ids128k-diverse.txt') -MaxNew 2048 -Tag 'v3-128k-frozen' -TimeoutMin 25 -Profile $prof
& 'D:\perf500k\run-arm.ps1' -Exe $exe -Model $model -Tokens (Join-Path $fx 'ids128k-diverse.txt') -MaxNew 2048 -Tag 'v3-128k-natural' -TimeoutMin 25 -Profile ''
# 3. the 500K acceptance pair: the prose prompt (frozen) and the code prompt (natural)
& 'D:\perf500k\run-arm.ps1' -Exe $exe -Model $model -Tokens (Join-Path $fx 'prompt500k-prose.txt') -MaxNew 8192 -Tag 'v3-500k-prose' -TimeoutMin 40 -Profile $prof
& 'D:\perf500k\run-arm.ps1' -Exe $exe -Model $model -Tokens (Join-Path $fx 'prompt500k-code.txt') -MaxNew 8192 -Tag 'v3-500k-code' -TimeoutMin 40 -Profile ''
'ALL DONE' | Set-Content (Join-Path $outDir 'seq-v3.done')
