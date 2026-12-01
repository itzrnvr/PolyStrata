$ProgressPreference='SilentlyContinue'
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action renew -Owner lane-perf500k -Minutes 24 | Out-Null
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action status
'--- deploy bench dir ---'
Get-ChildItem D:\PolyStrata-deploy\bench -ErrorAction SilentlyContinue | Select-Object Name,@{n='KB';e={[math]::Round($_.Length/1KB,0)}},LastWriteTime | Format-Table -AutoSize
'--- large token-ish files (>1MB) ---'
Get-ChildItem D:\PolyStrata, D:\PolyStrata-deploy -Recurse -File -ErrorAction SilentlyContinue |
  Where-Object { $_.Length -gt 1MB -and $_.Extension -match '^\.(txt|csv|json|ids)$' } |
  Select-Object FullName,@{n='MB';e={[math]::Round($_.Length/1MB,1)}} | Sort-Object MB -Descending | Select-Object -First 15 | Format-Table -AutoSize
'--- download progress ---'
$p='D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf.partial'
if (Test-Path $p) { "v2.1 IQ3_M partial: $([math]::Round((Get-Item $p).Length/1GB,2)) GB of 12.35 GB" }
