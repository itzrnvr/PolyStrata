$ProgressPreference='SilentlyContinue'
$exe='D:\PolyStrata-500k\engine\build-500k\strata-poly.exe'
$model='D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf'
$prof='D:\perf500k\profiles\expert-profile-frozen.txt'
$fx='D:\perf500k\fixtures'
$outDir='D:\perf500k\runs'
Remove-Item (Join-Path $outDir 'seq-iq3m.done') -Force -ErrorAction SilentlyContinue
if (-not (Test-Path $model)) { 'MODEL_MISSING' | Set-Content (Join-Path $outDir 'seq-iq3m.done'); exit 1 }

# the readiness smoke: the expert tensor types, the slot bytes, the resident count, the RAM headroom
$smoke = Join-Path $fx 'ids-smoke2k.txt'
if (-not (Test-Path $smoke)) {
  $ids = (Get-Content (Join-Path $fx 'ids128k-diverse.txt') -Raw).Trim() -split ','
  Set-Content -Path $smoke -Value ($ids[0..2047] -join ',') -NoNewline -Encoding ASCII
}
& 'D:\perf500k\run-arm.ps1' -Exe $exe -Model $model -Tokens $smoke -MaxNew 512 -Tag 'iq3m-smoke2k' -TimeoutMin 25 -Profile $prof
# the 128K pilot, frozen and natural
& 'D:\perf500k\run-arm.ps1' -Exe $exe -Model $model -Tokens (Join-Path $fx 'ids128k-diverse.txt') -MaxNew 2048 -Tag 'iq3m-ladder128k-frozen' -TimeoutMin 25 -Profile $prof
& 'D:\perf500k\run-arm.ps1' -Exe $exe -Model $model -Tokens (Join-Path $fx 'ids128k-diverse.txt') -MaxNew 2048 -Tag 'iq3m-ladder128k-natural' -TimeoutMin 25 -Profile ''
'ALL DONE' | Set-Content (Join-Path $outDir 'seq-iq3m.done')
