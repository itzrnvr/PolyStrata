$ProgressPreference='SilentlyContinue'
'--- start.ps1 key lines ---'
Select-String -Path D:\PolyStrata-deploy\start.ps1 -Pattern 'gpu-lock|acquire|renew|server.py|Start-Process|python|config|release.json|Owner|Purpose' | ForEach-Object { $_.LineNumber.ToString() + ': ' + $_.Line.Trim() } | Select-Object -First 45
'--- run dir ---'
Get-ChildItem D:\PolyStrata-deploy\run -ErrorAction SilentlyContinue | Select-Object Name,Length,LastWriteTime | Format-Table -AutoSize
'--- server pid / renew pid ---'
Get-Content D:\PolyStrata-deploy\run\server.pid -ErrorAction SilentlyContinue
Get-Content D:\PolyStrata-deploy\run\renew.pid -ErrorAction SilentlyContinue
