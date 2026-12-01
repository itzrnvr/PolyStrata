$ProgressPreference='SilentlyContinue'
if (Test-Path D:\perf500k\runs\seq-trace.done) { 'TRACE SEQUENCE DONE' } else { 'trace sequence running' }
foreach ($t in @('iq3m-trace2k','iq3m-trace128k')) {
  $csv = "D:\perf500k\runs\$t.csv"
  if (Test-Path $csv) {
    $n = (Get-Content $csv | Measure-Object -Line).Lines
    "=== $t.csv lines=$n ==="
    Get-Content $csv -TotalCount 4
    '  ...'
    Get-Content $csv -Tail 2
  } else { "$t.csv not yet" }
  $j = "D:\perf500k\runs\$t.json"
  if (Test-Path $j) { $o=Get-Content $j -Raw|ConvertFrom-Json; "  decode: $($o.decode_stats)" }
}
