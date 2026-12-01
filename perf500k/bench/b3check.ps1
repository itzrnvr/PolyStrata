$ProgressPreference='SilentlyContinue'
if (Test-Path D:\perf500k\patched3-build.done) { "build exit: $(Get-Content D:\perf500k\patched3-build.done)" } else { 'building' }
Get-Content D:\perf500k\patched3-build.log -Tail 4 -ErrorAction SilentlyContinue
Select-String -Path D:\perf500k\patched3-build.log -Pattern 'error' -ErrorAction SilentlyContinue | Select-Object -First 5 | ForEach-Object { $_.Line }
