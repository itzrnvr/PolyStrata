$ProgressPreference='SilentlyContinue'
if (Test-Path D:\perf500k\patched-build.done) { "done marker: $(Get-Content D:\perf500k\patched-build.done)" } else { 'still building' }
Get-Content D:\perf500k\patched-build.log -Tail 6 -ErrorAction SilentlyContinue
Get-Process cmake,ninja,cl,link -ErrorAction SilentlyContinue | Select-Object Id,ProcessName | Format-Table -AutoSize
$exe='D:\PolyStrata-500k\engine\build-500k\strata-poly.exe'
"exe: $((Get-Item $exe).LastWriteTime) $((Get-FileHash $exe -Algorithm SHA256).Hash)"
