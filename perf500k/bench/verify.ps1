$ProgressPreference='SilentlyContinue'
'--- C4996 in the patched build? ---'
$w = Select-String -Path D:\perf500k\patched-build.log -Pattern 'C4996|STRATA_DECODE_STATS|main.cpp\(5[0-9][0-9]\)' | Select-Object -First 8
if ($w) { $w | ForEach-Object { $_.Line } } else { 'none' }
'--- the patch in the worktree ---'
git -C D:\PolyStrata-500k diff --stat
'--- smoke fixture: 2048 ids from the diverse file ---'
New-Item -ItemType Directory -Force -Path D:\perf500k\smoke | Out-Null
$raw = Get-Content D:\PolyStrata\terminal\ids250k-diverse.txt -Raw
$ids = $raw.Trim() -split ','
"total ids in ids250k-diverse.txt: $($ids.Count)"
$smoke = ($ids[0..2047] -join ',')
Set-Content -Path D:\perf500k\smoke\ids2k.txt -Value $smoke -NoNewline -Encoding ASCII
$smoke2 = ($ids[0..65535] -join ',')
Set-Content -Path D:\perf500k\smoke\ids64k.txt -Value $smoke2 -NoNewline -Encoding ASCII
"smoke2k ids: $((Get-Content D:\perf500k\smoke\ids2k.txt -Raw).Split(',').Count)"
"smoke64k ids: $((Get-Content D:\perf500k\smoke\ids64k.txt -Raw).Split(',').Count)"
(Get-FileHash D:\perf500k\smoke\ids2k.txt -Algorithm SHA256).Hash
