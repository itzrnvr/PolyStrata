$ProgressPreference='SilentlyContinue'
'=== everything that belongs to the fan controller or OMEN, oldest first ==='
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'FanControl|OmenMon|OMENCommandCenter|LightStudio|OverlayHelper|HPDisplayCenter' -or $_.Name -match '^OmenMon' } | Sort-Object CreationDate | ForEach-Object {
  $c = ($_.CommandLine -replace '\s+', ' '); if ($c.Length -gt 150) { $c = $c.Substring(0, 150) }
  '{0} pid={1} {2}' -f $_.CreationDate.ToString('MM-dd HH:mm:ss'), $_.ProcessId, $c
}
'=== how OMEN Gaming Hub starts at login ==='
$p = Get-CimInstance Win32_Process -Filter 'ProcessId=17196'; if ($p) { "parent 17196 = $($p.Name) : $($p.CommandLine)" } else { 'parent 17196 has exited' }
try { $x = (Get-AppxPackage -Name 'AD2F1837.OMENCommandCenter' | Get-AppxPackageManifest).Package.Applications.Application.Extensions.Extension | Where-Object { "$($_.Category)" -match 'startup' }; if ($x) { $x | ForEach-Object { "appx extension: $($_.OuterXml.Substring(0, [Math]::Min(260, $_.OuterXml.Length)))" } } else { 'appx manifest: no startup extension found by this query' } } catch { "appx manifest error: $($_.Exception.Message)" }
$k = 'HKCU:\Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\SystemAppData\AD2F1837.OMENCommandCenter_v10z8vjag6ke6'
if (Test-Path $k) { Get-ChildItem $k -ErrorAction SilentlyContinue | ForEach-Object { $s = (Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue).State; "startup task $($_.PSChildName) State=$s" } } else { 'startup task key not found' }
Get-CimInstance Win32_StartupCommand | Where-Object { $_.Command -match 'OMEN|Omen|HP|FanControl' } | ForEach-Object { "startup command [$($_.Location)] $($_.Name) : $($_.Command)" }
'=== tasks that can relaunch it ==='
Get-ScheduledTask -ErrorAction SilentlyContinue | Where-Object { (($_.Actions | ForEach-Object { "$($_.Execute) $($_.Arguments)" }) -join ' ') -match 'OMENCommandCenter|OmenGamingHub|OMEN|HP\\Omen|HPDisplayCenter|LightStudio' } | ForEach-Object { $a = (($_.Actions | ForEach-Object { "$($_.Execute) $($_.Arguments)" }) -join ' ; '); "$($_.State) $($_.TaskPath)$($_.TaskName) | $($a.Substring(0, [Math]::Min(120, $a.Length)))" }
'=== watcher scripts and which task starts them ==='
foreach ($f in 'Failsafe\run-omenfailsafe-hidden.vbs','Failsafe\run-omenhealthwatch-hidden.vbs','run-killer-hidden.vbs','run-omen-guard-keepalive-hidden.vbs','v2\killer_supervisor.ps1') { $p2 = Join-Path D:\FanControl $f; if (Test-Path $p2) { "--- $f"; Get-Content $p2 | Select-Object -First 8 | ForEach-Object { $_.Substring(0, [Math]::Min(170, $_.Length)) } } }
'=== END ==='
