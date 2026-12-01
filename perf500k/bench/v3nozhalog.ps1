$ProgressPreference='SilentlyContinue'
Get-Content D:\perf500k\runs\v3-smoke2k-nozha.log -Tail 16 -ErrorAction SilentlyContinue
'--- json ---'
Get-Content D:\perf500k\runs\v3-smoke2k-nozha.json -Raw -ErrorAction SilentlyContinue
