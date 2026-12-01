$ProgressPreference='SilentlyContinue'
for ($i=0; $i -lt 8; $i++) {
  Start-Sleep -Seconds 420
  if (Test-Path D:\perf500k\runs\seq500k-code.done) { 'arm done; stopping renew loop'; break }
  & D:\PolyStrata\gpu\gpu-lock.ps1 -Action renew -Owner lane-perf500k -Minutes 24 | Out-Null
}
