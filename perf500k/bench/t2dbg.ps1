$ProgressPreference='SilentlyContinue'
Get-ChildItem D:\perf500k\runs -Filter 'iq3m-trace128k-ng*' | Select-Object Name,Length,LastWriteTime | Format-Table -AutoSize
'--- log ---'
Get-Content D:\perf500k\runs\iq3m-trace128k-ng.log -Tail 15 -ErrorAction SilentlyContinue
'--- json ---'
Get-Content D:\perf500k\runs\iq3m-trace128k-ng.json -Raw -ErrorAction SilentlyContinue | Select-Object -First 1
