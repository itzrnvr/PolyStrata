$ProgressPreference='SilentlyContinue'
if (Test-Path D:\perf500k\runs\seq-rank.done) { 'DONE' } else { 'running' }
$j='D:\perf500k\runs\iq3m-128k-decoderank.json'
if (Test-Path $j) {
  $o=Get-Content $j -Raw|ConvertFrom-Json
  "wall=$($o.wall_s)s"
  "  $($o.decode_stats)"
  "  $($o.engine_summary)"
  Select-String -Path D:\perf500k\runs\iq3m-128k-decoderank.log -Pattern 'cache set|experts in VRAM' | ForEach-Object { '  ' + $_.Line.Trim() }
}
