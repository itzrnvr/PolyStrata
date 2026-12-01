$ProgressPreference='SilentlyContinue'
$om = 'C:\Users\babys\Downloads\OmenMon-0.61.1-Release\OmenMon.exe'
$o = 'D:\perf500k\oc\ec-dump.txt'; $e = 'D:\perf500k\oc\ec-dump.err'
$p = Start-Process -FilePath $om -ArgumentList @('-Ec') -NoNewWindow -PassThru -RedirectStandardOutput $o -RedirectStandardError $e
if (-not $p.WaitForExit(45000)) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue; 'no answer in 45 s (stopped)' } else { 'dump finished' }
$t = @(Get-Content $o, $e -ErrorAction SilentlyContinue)
"lines: $($t.Count)"
$t | Where-Object { $_ -match '\[[A-Za-z0-9_ ]+\]' } | ForEach-Object { $_.Substring(0, [Math]::Min(95, $_.Length)) }
'--- errors ---'
$t | Where-Object { $_ -match 'Exception' } | Select-Object -First 3
'OmenMon processes: ' + ((Get-Process -Name OmenMon -ErrorAction SilentlyContinue | ForEach-Object Id) -join ',')
'=== END ==='
