$ProgressPreference='SilentlyContinue'
if (Test-Path D:\perf500k\runs\seq-trace2.done) { 'DONE' } else { 'running' }
$csv='D:\perf500k\runs\iq3m-trace128k-ng.csv'
if (Test-Path $csv) {
  "csv lines: $((Get-Content $csv | Measure-Object -Line).Lines)  bytes: $((Get-Item $csv).Length)"
  Get-Content $csv -TotalCount 3
  Get-Content $csv -Tail 2
}
$j='D:\perf500k\runs\iq3m-trace128k-ng.json'
if (Test-Path $j) { $o=Get-Content $j -Raw|ConvertFrom-Json; "decode: $($o.decode_stats)" }
