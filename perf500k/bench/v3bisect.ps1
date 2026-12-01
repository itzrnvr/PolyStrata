$ProgressPreference='SilentlyContinue'
Remove-Item Env:\STRATA_INK_ZHA -ErrorAction SilentlyContinue
$exe='D:\PolyStrata-deploy\engine\strata-poly.exe'
$model='D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3-IQ3_M.gguf'
$ids = (Get-Content D:\perf500k\fixtures\ids-smoke2k.txt -Raw).Trim() -split ','
foreach ($n in @(8, 64, 256, 1024, 2048)) {
  $f = "D:\perf500k\runs\tiny-$n.txt"
  Set-Content -Path $f -Value ($ids[0..($n-1)] -join ',') -NoNewline -Encoding ASCII
  $sw=[Diagnostics.Stopwatch]::StartNew()
  $out = & $exe --model $model --tokens "@$f" --max-new 4 --max-context 524288 --kv q8_0 --attn-requant q5_0 --loop-bf16 --tail-skip 5 --ram-experts-mib -1 --threads 11 --lookup 0 2>&1
  $rc = $LASTEXITCODE
  $tail = ($out | Select-Object -Last 1).ToString()
  "v3 prompt=$n exit=$rc wall=$([math]::Round($sw.Elapsed.TotalSeconds,1))s last=[$tail]"
}
'--- control: v2.1, same tiny prompts ---'
$model2='D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf'
foreach ($n in @(8, 2048)) {
  $f = "D:\perf500k\runs\tiny-$n.txt"
  $out = & $exe --model $model2 --tokens "@$f" --max-new 4 --max-context 524288 --kv q8_0 --attn-requant q5_0 --loop-bf16 --tail-skip 5 --ram-experts-mib -1 --threads 11 --lookup 0 2>&1
  "v2.1 prompt=$n exit=$LASTEXITCODE last=[$(($out | Select-Object -Last 1).ToString())]"
}
