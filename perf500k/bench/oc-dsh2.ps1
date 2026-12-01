$ProgressPreference='SilentlyContinue'
$s = Join-Path $env:USERPROFILE '.dsh\sessions\--C-Users-babys-Documents-code-omen-dash--'
'=== omen-dash sessions (date, KB compressed) ==='
Get-ChildItem $s -Directory | ForEach-Object { $f = Get-ChildItem $_.FullName -Recurse -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1; "{0}  {1,6} KB  {2}" -f $f.LastWriteTime.ToString('MM-dd HH:mm'), [int]($f.Length/1KB), $_.Name } | Sort-Object
$all = Get-ChildItem $s -Recurse -File -ErrorAction SilentlyContinue
"total: $($all.Count) files, $([int](($all | Measure-Object Length -Sum).Sum/1KB)) KB"
'=== C:\Users\babys\Documents\code\omen-dash (top level) ==='
Get-ChildItem C:\Users\babys\Documents\code\omen-dash -Force -ErrorAction SilentlyContinue | Sort-Object LastWriteTime | ForEach-Object { "$(if ($_.PSIsContainer) {'<DIR>'} else {[string][int]($_.Length/1KB) + ' KB'}) $($_.LastWriteTime.ToString('MM-dd HH:mm')) $($_.Name)" } | Select-Object -First 45
'=== END ==='
