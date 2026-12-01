$ProgressPreference='SilentlyContinue'
'--- monitor.log tail ---'
Get-Content D:\PolyStrata\gpu\monitor.log -Tail 25 -ErrorAction SilentlyContinue
'--- alerts tail ---'
Get-Content D:\PolyStrata\gpu\alerts.log -Tail 12 -ErrorAction SilentlyContinue
'--- gpu-events tail ---'
Get-Content D:\PolyStrata\gpu\gpu-events.log -Tail 8
