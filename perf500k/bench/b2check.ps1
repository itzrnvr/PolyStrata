$ProgressPreference='SilentlyContinue'
if (Test-Path D:\perf500k\patched2-build.done) { "build exit: $(Get-Content D:\perf500k\patched2-build.done)" } else { 'building' }
Get-Content D:\perf500k\patched2-build.log -Tail 6 -ErrorAction SilentlyContinue
$exe='D:\PolyStrata-500k\engine\build-500k\strata-poly.exe'
"exe: $((Get-Item $exe).LastWriteTime) $((Get-FileHash $exe -Algorithm SHA256).Hash)"
'--- errors from the new code? ---'
Select-String -Path D:\perf500k\patched2-build.log -Pattern 'error|trace_route|trace_drain|trace_pass_visit' -ErrorAction SilentlyContinue | Select-Object -First 8 | ForEach-Object { $_.Line }
