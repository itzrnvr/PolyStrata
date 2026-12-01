$ProgressPreference='SilentlyContinue'
Get-Content D:\perf500k\runs\iq3m-500k-code.log -Tail 8 -ErrorAction SilentlyContinue
'--- done? ---'
if (Test-Path D:\perf500k\runs\seq500k-code.done) { 'DONE' } else { 'running' }
