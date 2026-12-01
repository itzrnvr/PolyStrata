$ProgressPreference='SilentlyContinue'
$exe='D:\PolyStrata-500k\engine\build-500k\strata-poly.exe'
$model='D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf'
$prof='D:\perf500k\profiles\expert-profile-decode-rank.txt'
$fx='D:\perf500k\fixtures'
$outDir='D:\perf500k\runs'
Remove-Item (Join-Path $outDir 'seq-zhatime.done') -Force -ErrorAction SilentlyContinue
& 'D:\perf500k\run-arm.ps1' -Exe $exe -Model $model -Tokens (Join-Path $fx 'prompt500k-prose.txt') -MaxNew 4096 -Tag 'iq3m-500k-zhatime' -TimeoutMin 40 -Profile $prof -NoGraphs -ZhaTime 64
'ALL DONE' | Set-Content (Join-Path $outDir 'seq-zhatime.done')
