$ProgressPreference='SilentlyContinue'
Get-ChildItem D:\models\inkling-unbound\ -ErrorAction SilentlyContinue | Select-Object Name,@{n='GB';e={[math]::Round($_.Length/1GB,2)}},LastWriteTime | Format-Table -AutoSize
'--- staging ---'
Get-ChildItem D:\perf500k\staging\ -ErrorAction SilentlyContinue | Select-Object Name,@{n='MB';e={[math]::Round($_.Length/1MB,1)}},LastWriteTime | Format-Table -AutoSize
if (Test-Path D:\perf500k\staging\gguf-download.done) { 'DONE: ' + (Get-Content D:\perf500k\staging\gguf-download.done) } else { 'not done' }
if (Test-Path D:\perf500k\staging\gguf-download.log) { Get-Content D:\perf500k\staging\gguf-download.log -Tail 6 }
'--- curl running? ---'
Get-Process curl -ErrorAction SilentlyContinue | Select-Object Id,CPU | Format-Table -AutoSize
