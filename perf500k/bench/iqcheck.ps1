$ProgressPreference='SilentlyContinue'
if (Test-Path D:\perf500k\runs\seq-iq3m.done) { 'SEQUENCE DONE' } else { 'sequence running' }
foreach ($t in @('iq3m-smoke2k','iq3m-ladder128k-frozen','iq3m-ladder128k-natural')) {
  $j = "D:\perf500k\runs\$t.json"
  if (Test-Path $j) {
    $o = Get-Content $j -Raw | ConvertFrom-Json
    "=== $t === wall=$($o.wall_s)s free_ram_before=$($o.before.free_ram_mib) free_ram_after=$($o.after.free_ram_mib) gpu_after=$($o.after.gpu)"
    "  engine: $($o.engine_summary)"
    "  decode: $($o.decode_stats)"
  }
}
'--- load lines (the readiness facts) ---'
Select-String -Path D:\perf500k\runs\iq3m-smoke2k.log -Pattern 'expert slot bytes|cache set|experts in VRAM|tail skip|ZHA index|drafter off' -ErrorAction SilentlyContinue | ForEach-Object { '  ' + $_.Line.Trim() }
