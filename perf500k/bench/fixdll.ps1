$ProgressPreference='SilentlyContinue'
$dst = 'D:\PolyStrata-500k\engine\build-500k'
foreach ($d in @('cublas64_13.dll','cublasLt64_13.dll','cudart64_13.dll','nvblas64_13.dll')) {
  Copy-Item "D:\PolyStrata-deploy\engine\$d" "$dst\$d" -Force
  "copied $d"
}
Get-ChildItem $dst -Filter *.dll | Select-Object Name,@{n='KB';e={[math]::Round($_.Length/1KB,0)}} | Format-Table -AutoSize
'--- help test ---'
$o = & "$dst\strata-poly.exe" --help 2>&1
"exit=$LASTEXITCODE lines=$($o.Count)"
($o | Select-Object -First 2) -join ' | '
'--- renew the window ---'
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action renew -Owner lane-perf500k -Minutes 24
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action status
