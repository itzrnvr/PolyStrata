$ProgressPreference='SilentlyContinue'
Remove-Item Env:\STRATA_INK_ZHA -ErrorAction SilentlyContinue
'--- what is in D:\PolyStrata-zha\engine\build-zha ? ---'
$exe='D:\PolyStrata-zha\engine\build-zha\strata-poly.exe'
if (Test-Path $exe) {
  "exe: $((Get-Item $exe).LastWriteTime) $((Get-Item $exe).Length) bytes"
  "sha: $((Get-FileHash $exe -Algorithm SHA256).Hash)"
} else { 'no build-zha exe'; exit }
Set-Location D:\PolyStrata-zha
'--- git rev of that tree ---'
git -C D:\PolyStrata-zha log --oneline -1
git -C D:\PolyStrata-zha status --short --branch | Select-Object -First 3
'--- run it on the local v3 (8 tokens) ---'
$sw=[Diagnostics.Stopwatch]::StartNew()
$out = & $exe --model 'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3-IQ3_M.gguf' --tokens '@D:\perf500k\fixtures\ids-smoke2k.txt' --max-new 8 --max-context 524288 --kv q8_0 --attn-requant q5_0 --loop-bf16 --tail-skip 5 --ram-experts-mib -1 --threads 11 --lookup 0 2>&1
"EXIT=$LASTEXITCODE wall=$([math]::Round($sw.Elapsed.TotalSeconds,1))s"
($out | Select-Object -Last 4) -join ' | '
