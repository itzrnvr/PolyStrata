$ProgressPreference='SilentlyContinue'
if (Test-Path D:\perf500k\runs\seq-v3.done) { 'BATTERY DONE' } else { 'battery running' }
foreach ($t in @('v3-smoke2k','v3-128k-frozen','v3-128k-natural','v3-500k-prose','v3-500k-code')) {
  $j = "D:\perf500k\runs\$t.json"
  if (Test-Path $j) {
    $o = Get-Content $j -Raw | ConvertFrom-Json
    "=== $t === wall=$($o.wall_s)s free_ram_after=$($o.after.free_ram_mib) MiB"
    "  $($o.decode_stats)"
    "  $($o.engine_summary)"
  } elseif (Test-Path "D:\perf500k\runs\$t.log") {
    "$t running; last window:"
    Select-String -Path "D:\perf500k\runs\$t.log" -Pattern 'decode-window' | Select-Object -Last 1 | ForEach-Object { '    ' + $_.Line }
  }
}
'--- v3 load facts (from the smoke arm) ---'
Select-String -Path D:\perf500k\runs\v3-smoke2k.log -Pattern 'expert slot bytes|cache set|experts in VRAM|ZHA index|drafter off|loaded in' -ErrorAction SilentlyContinue | ForEach-Object { '  ' + $_.Line.Trim() }
