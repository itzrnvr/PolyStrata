$ProgressPreference='SilentlyContinue'
$src = Get-ChildItem D:\OmenMon-src -Recurse -File -Include *.cs -ErrorAction SilentlyContinue | Where-Object { $_.FullName -notmatch '\\(obj|bin)\\' }
"source files: $($src.Count)"
'--- newest 6 source files ---'
$src | Sort-Object LastWriteTime -Descending | Select-Object -First 6 | ForEach-Object { "$($_.LastWriteTime.ToString('MM-dd HH:mm')) $($_.FullName.Substring(12))" }
'--- where the mailbox, the fan switch and the seat appear ---'
$src | Select-String -Pattern 'command\.json|status\.json|SFAN|SetFanSpeed|Quiet|Duty|Mailbox|mailbox' -ErrorAction SilentlyContinue | Select-Object -First 26 | ForEach-Object { "$($_.Path.Substring(12)):$($_.LineNumber): $($_.Line.Trim().Substring(0, [Math]::Min(125, $_.Line.Trim().Length)))" }
'--- git state of the custom source ---'
git -C D:\OmenMon-src status --short 2>&1 | Select-Object -First 12 | ForEach-Object { "$_" }
git -C D:\OmenMon-src log --oneline -4 2>&1 | ForEach-Object { "$_" }
'--- who consumes the levels: scripts that read command.json or the cmdq ---'
Get-ChildItem D:\FanControl -Recurse -File -Include *.cs,*.py -ErrorAction SilentlyContinue | Where-Object { $_.FullName -notmatch '\\(venv|obj|bin\\[a-z0-9]|preview|retired_v1|__pycache__)\\' } | Select-String -Pattern 'command\.json' -ErrorAction SilentlyContinue | Group-Object Path | Sort-Object Count -Descending | Select-Object -First 8 | ForEach-Object { "$($_.Count)x $($_.Name.Substring(14))" }
'=== END ==='
