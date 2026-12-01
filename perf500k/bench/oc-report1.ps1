$ProgressPreference='SilentlyContinue'
$f = Get-Item D:\FanControl\GPU_POWER_REPORT.md -ErrorAction SilentlyContinue
"=== GPU_POWER_REPORT.md  ($($f.LastWriteTime.ToString('MM-dd HH:mm')), $([int]($f.Length/1KB)) KB) ==="
Get-Content D:\FanControl\GPU_POWER_REPORT.md -ErrorAction SilentlyContinue | ForEach-Object { $_.Substring(0, [Math]::Min(205, $_.Length)) }
'=== other documents in D:\FanControl ==='
Get-ChildItem D:\FanControl -File -Filter '*.md' -ErrorAction SilentlyContinue | ForEach-Object { "$($_.LastWriteTime.ToString('MM-dd HH:mm')) $([int]($_.Length/1KB)) KB $($_.Name)" }
'=== AGENTS.global.md: lines about reboots, fans, temperature, power, Omen ==='
Select-String -Path (Join-Path $env:USERPROFILE '.dsh\AGENTS.global.md') -Pattern 'reboot|restart|fan|temperat|temp\b|power|Omen|bearing|turbo|never|must not|do not' | Select-Object -First 34 | ForEach-Object { "L$($_.LineNumber): $($_.Line.Trim().Substring(0, [Math]::Min(190, $_.Line.Trim().Length)))" }
'=== END ==='
