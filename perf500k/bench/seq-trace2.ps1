$ProgressPreference='SilentlyContinue'
$exe='D:\PolyStrata-500k\engine\build-500k\strata-poly.exe'
$model='D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf'
$prof='D:\perf500k\profiles\expert-profile-frozen.txt'
$fx='D:\perf500k\fixtures'
$outDir='D:\perf500k\runs'
Remove-Item (Join-Path $outDir 'seq-trace2.done') -Force -ErrorAction SilentlyContinue
& 'D:\perf500k\run-arm.ps1' -Exe $exe -Model $model -Tokens (Join-Path $fx 'ids128k-diverse.txt') -MaxNew 2048 -Tag 'iq3m-trace128k-ng' -TimeoutMin 25 -Profile $prof -Trace (Join-Path $outDir 'iq3m-trace128k-ng.csv') -NoGraphs
'ALL DONE' | Set-Content (Join-Path $outDir 'seq-trace2.done')
