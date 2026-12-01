$ProgressPreference='SilentlyContinue'
$exe='D:\PolyStrata-500k\engine\build-500k\strata-poly.exe'
$model='D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf'
$fx='D:\perf500k\fixtures'
$outDir='D:\perf500k\runs'
Remove-Item (Join-Path $outDir 'seq-rank.done') -Force -ErrorAction SilentlyContinue
& 'D:\perf500k\run-arm.ps1' -Exe $exe -Model $model -Tokens (Join-Path $fx 'ids128k-diverse.txt') -MaxNew 2048 -Tag 'iq3m-128k-decoderank' -TimeoutMin 25 -Profile 'D:\perf500k\profiles\expert-profile-decode-rank.txt'
'ALL DONE' | Set-Content (Join-Path $outDir 'seq-rank.done')
