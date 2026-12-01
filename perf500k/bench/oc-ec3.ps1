$ProgressPreference='SilentlyContinue'
$om = 'C:\Users\babys\Downloads\OmenMon-0.61.1-Release\OmenMon.exe'
'=== OmenDash status.json now ==='
(Get-Content D:\FanControl\status.json -Raw -ErrorAction SilentlyContinue)
'=== EC registers, read only ==='
& $om -Ec OMCC SRP1 SRP2 RPM1 RPM2 SFAN 2>&1 | ForEach-Object { "$_" } | Select-Object -First 14
'=== BIOS state, read only ==='
& $om -Bios FanCount FanLevel FanMax FanMode Temp Throttling Gpu 2>&1 | ForEach-Object { "$_" } | Select-Object -First 16
'=== how the OmenDash scripts reach the hardware ==='
$files = Get-ChildItem D:\FanControl -Recurse -File -Include *.py,*.cmd,*.ps1 -ErrorAction SilentlyContinue | Where-Object { $_.FullName -notmatch '\\(venv|retired_v1|obj|bin|preview|feedback|__pycache__|Dash\\)\\' }
"script files: $($files.Count)"
$files | ForEach-Object {
  $t = [IO.File]::ReadAllText($_.FullName)
  $n = [regex]::Matches($t, 'OmenMon\.exe').Count; $e = [regex]::Matches($t, 'R0OmenMon|DeviceIoControl|CreateFile[ABW]?[,(]').Count
  $s = [regex]::Matches($t, 'status\.json').Count; $c = [regex]::Matches($t, 'command\.json|cmdq').Count
  if ($n + $e + $s + $c -gt 0) { [pscustomobject]@{ f = $_.FullName.Substring(14); kb = [int]($_.Length/1KB); om = $n; drv = $e; st = $s; cmd = $c } }
} | Sort-Object om -Descending | Select-Object -First 20 | ForEach-Object { "$($_.f) ($($_.kb) KB): OmenMon.exe x$($_.om), raw-driver x$($_.drv), status.json x$($_.st), command/cmdq x$($_.cmd)" }
'--- OmenMon command lines used inside the scripts ---'
$files | ForEach-Object { Select-String -Path $_.FullName -Pattern 'OmenMon(\.exe)?"?\s+-\w+[^"\r\n]{0,60}' -AllMatches -ErrorAction SilentlyContinue | ForEach-Object { $_.Matches } } | ForEach-Object { ($_.Value -replace '\s+',' ') } | Group-Object | Sort-Object Count -Descending | Select-Object -First 18 | ForEach-Object { "$($_.Count)x $($_.Name)" }
'=== OMEN Gaming Hub: how it is started ==='
Get-ScheduledTask -ErrorAction SilentlyContinue | Where-Object { $_.TaskName -match 'OMEN|Omen' -or (($_.Actions | ForEach-Object { "$($_.Execute) $($_.Arguments)" }) -join ' ') -match 'OMENCommandCenter' } | ForEach-Object { $a = (($_.Actions | ForEach-Object { "$($_.Execute) $($_.Arguments)" }) -join ' ; '); "$($_.State) $($_.TaskPath)$($_.TaskName) | $($a.Substring(0, [Math]::Min(110, $a.Length)))" }
foreach ($k in 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run','HKLM:\Software\Microsoft\Windows\CurrentVersion\Run') { $p = Get-ItemProperty $k -ErrorAction SilentlyContinue; if ($p) { $p.PSObject.Properties | Where-Object { $_.Name -match 'OMEN|Omen|^HP' } | ForEach-Object { "run key $($_.Name) = $($_.Value)" } } }
Get-ChildItem "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup" -ErrorAction SilentlyContinue | ForEach-Object { "startup folder: $($_.Name)" }
try { (Get-AppxPackage -Name 'AD2F1837.OMENCommandCenter' | Get-AppxPackageManifest).Package.Applications.Application.Extensions.Extension | Where-Object { "$($_.Category)" -match 'startup' } | ForEach-Object { "appx startup extension: $($_.StartPage)" } } catch { "appx manifest: $($_.Exception.Message)" }
Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'OmenCommandCenter|HPOmen|hpomencustomcap|OMENLight|OMENAudio' } | ForEach-Object { "$($_.Name) pid=$($_.ProcessId) parent=$($_.ParentProcessId) started=$($_.CreationDate.ToString('MM-dd HH:mm:ss'))" }
Get-Service | Where-Object { $_.Name -match 'OMEN|Omen|^HP' } | ForEach-Object { "service $($_.Status) $($_.StartType) $($_.Name)" }
'=== END ==='
