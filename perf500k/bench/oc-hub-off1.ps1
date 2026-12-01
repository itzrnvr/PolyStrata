$ProgressPreference='SilentlyContinue'
$om = 'C:\Users\babys\Downloads\OmenMon-0.61.1-Release\OmenMon.exe'
$name = 'AD2F1837.OMENCommandCenter'
'=== before ==='
$pkg = Get-AppxPackage -Name $name
"installed for this user: $([bool]$pkg)  $($pkg.PackageFullName)"
"startup task State (1 = disabled, 2 = enabled): $((Get-ItemProperty 'HKCU:\Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\SystemAppData\AD2F1837.OMENCommandCenter_v10z8vjag6ke6\OmenBackground' -ErrorAction SilentlyContinue).State)"
'--- do other installed HP apps depend on it? ---'
$depend = @()
Get-AppxPackage | Where-Object { $_.Name -ne $name -and ($_.Name -match 'AD2F1837|HP|OMEN') } | ForEach-Object { $p = $_; @($p.Dependencies) | Where-Object { $_ -match 'OMENCommandCenter' } | ForEach-Object { $depend += "$($p.Name)" } }
"apps that list it as a dependency: $(if ($depend.Count) { $depend -join ', ' } else { 'none' })"
'--- installed HP / OMEN packages ---'
Get-AppxPackage | Where-Object { $_.Name -match 'AD2F1837|OMEN' } | ForEach-Object { "$($_.Name) $($_.Version)" }
if ($depend.Count -gt 0) { 'STOPPED: another app depends on it; nothing was uninstalled.'; '=== END ==='; exit 0 }
'=== 1. processes ==='
Get-Process -Name OmenCommandCenterBackground,OmenBGMonitor,OmenGamingHub -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 2
"running now: $(@(Get-Process -Name OmenCommandCenterBackground,OmenBGMonitor,OmenGamingHub -ErrorAction SilentlyContinue).Count)"
'=== 2. uninstall for this user ==='
if ($pkg) { try { $pkg | Remove-AppxPackage -ErrorAction Stop; 'uninstalled for this user' } catch { "uninstall failed: $($_.Exception.Message)" } } else { 'was not installed for this user' }
"still installed for this user: $([bool](Get-AppxPackage -Name $name))"
'=== 3. remove the copy Windows keeps for new accounts ==='
try {
  $prov = @(Get-AppxProvisionedPackage -Online -ErrorAction Stop | Where-Object { $_.DisplayName -match 'OMENCommandCenter' })
  if ($prov.Count -eq 0) { 'no provisioned copy found' }
  foreach ($p in $prov) { $r = $p | Remove-AppxProvisionedPackage -Online -ErrorAction Stop; "deprovisioned $($p.PackageName)  restart needed: $($r.RestartNeeded)" }
} catch { "deprovision failed: $($_.Exception.Message)" }
"provisioned copies left: $(@(Get-AppxProvisionedPackage -Online -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -match 'OMENCommandCenter' }).Count)"
'=== after: what else of OMEN / HP starts by itself ==='
Get-ScheduledTask -ErrorAction SilentlyContinue | Where-Object { $_.TaskPath -eq '\' -and $_.TaskName -match 'Omen|OMEN' } | ForEach-Object { $a = (($_.Actions | ForEach-Object { "$($_.Execute) $($_.Arguments)" }) -join ' ; '); "task $($_.State) $($_.TaskName) | $($a.Substring(0, [Math]::Min(95, $a.Length)))" }
Get-Service -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'Omen|OMEN|^HP[A-Z]' } | ForEach-Object { "service $($_.Status) $($_.StartType) $($_.Name)" }
Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'OmenCommandCenter|OmenBGMonitor|LightStudio|HPDisplayCenter|OverlayHelper|OmenInstallMonitor' } | ForEach-Object { "still running: $($_.Name) pid=$($_.Id)" }
'=== OmenMon firmware path without OMEN Hub ==='
$job = Start-Job -ArgumentList $om -ScriptBlock { param($om) & $om "-Bios","FanLevel" 2>&1 | ForEach-Object { "$_" } }
$done = Wait-Job $job -Timeout 25
if ($done) { (Receive-Job $job | Where-Object { "$_" -match 'Fan #' } | ForEach-Object { ("$_".Trim() -replace ' = 0b[01]+', '') }) -join ' | ' } else { 'firmware read: no answer in 25 s' }
Stop-Job $job -ErrorAction SilentlyContinue; Remove-Job $job -Force -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "Name='OmenMon.exe'" | Where-Object { $_.CommandLine -match '-Bios' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
'OmenDash status: ' + (Get-Content D:\FanControl\status.json -Raw -ErrorAction SilentlyContinue)
"OmenMon window running: $(@(Get-Process -Name OmenMon -ErrorAction SilentlyContinue).Count)  steward=$( @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'vib_watchdog' }).Count ) killer2=$( @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'killer2\.py' }).Count ) tray=$( @(Get-Process -Name OmenDash -ErrorAction SilentlyContinue).Count )"
'=== END ==='
