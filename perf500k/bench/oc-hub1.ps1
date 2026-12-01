$ProgressPreference='SilentlyContinue'
$omdir = 'C:\Users\babys\Downloads\OmenMon-0.61.1-Release\OmenMon.exe'
'=== OmenMon processes before (the tray must be the only one) ==='
Get-CimInstance Win32_Process -Filter "Name='OmenMon.exe'" | ForEach-Object { "pid=$($_.ProcessId) started=$($_.CreationDate.ToString('HH:mm:ss')) cmd=$($_.CommandLine)" }
$stray = @(Get-CimInstance Win32_Process -Filter "Name='OmenMon.exe'" | Where-Object { $_.CommandLine -match '\s-(Ec|Bios|Prog)\s' })
if ($stray.Count -gt 0) { $stray | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; "stopped a hung CLI-mode OmenMon pid=$($_.ProcessId)" } } else { 'no hung CLI-mode OmenMon' }
'=== OMEN Gaming Hub background before ==='
Get-Process -Name OmenCommandCenterBackground,OmenBGMonitor,OmenGamingHub -ErrorAction SilentlyContinue | ForEach-Object { "$($_.Name) pid=$($_.Id) started=$($_.StartTime.ToString('HH:mm:ss'))" }
$k = 'HKCU:\Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\SystemAppData\AD2F1837.OMENCommandCenter_v10z8vjag6ke6\OmenBackground'
"startup task OmenBackground, State before: $((Get-ItemProperty $k -ErrorAction SilentlyContinue).State)  (2 = enabled, 1 = disabled)"
'=== stop the background ==='
Stop-Process -Name OmenCommandCenterBackground -Force -ErrorAction SilentlyContinue
Stop-Process -Name OmenBGMonitor -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 3
$left = @(Get-Process -Name OmenCommandCenterBackground,OmenBGMonitor,OmenGamingHub -ErrorAction SilentlyContinue)
"still running: $(if ($left.Count) { ($left | ForEach-Object { "$($_.Name) pid=$($_.Id)" }) -join ', ' } else { 'none' })"
'=== disable its startup task ==='
try { Set-ItemProperty -Path $k -Name State -Value 1 -Type DWord -ErrorAction Stop; "startup task OmenBackground, State after: $((Get-ItemProperty $k).State)" } catch { "could not set the state: $($_.Exception.Message)" }
'=== 60 seconds later ==='
Start-Sleep -Seconds 60
$again = @(Get-Process -Name OmenCommandCenterBackground,OmenBGMonitor,OmenGamingHub -ErrorAction SilentlyContinue)
"Gaming Hub background after 60 s: $(if ($again.Count) { ($again | ForEach-Object { "$($_.Name) pid=$($_.Id)" }) -join ', ' } else { 'still gone' })"
'OmenDash status: ' + (Get-Content D:\FanControl\status.json -Raw -ErrorAction SilentlyContinue)
'=== one EC reading, guarded ==='
$out = 'D:\perf500k\oc\ec-read.txt'; $err = 'D:\perf500k\oc\ec-read.err'
$p = Start-Process -FilePath $omdir -ArgumentList '-Ec','SFAN','OMCC','SRP1','SRP2','RPM1','RPM2' -NoNewWindow -PassThru -RedirectStandardOutput $out -RedirectStandardError $err
if (-not $p.WaitForExit(20000)) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue; 'EC read: no answer in 20 s, stopped' } else { "EC read finished, exit $($p.ExitCode)" }
Get-Content $out, $err -ErrorAction SilentlyContinue | Where-Object { $_ -and $_ -notmatch '^\s+at |^System\.Management' } | Select-Object -First 16 | ForEach-Object { $_.Substring(0, [Math]::Min(170, $_.Length)) }
'OmenMon processes after: ' + ((Get-CimInstance Win32_Process -Filter "Name='OmenMon.exe'" | ForEach-Object { "pid=$($_.ProcessId)" }) -join ', ')
'=== END ==='
