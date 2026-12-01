$ProgressPreference='SilentlyContinue'
$j='D:\perf500k\runs\iq3m-ladder128k-natural.json'
if (Test-Path $j) {
  $o = Get-Content $j -Raw | ConvertFrom-Json
  "natural arm wall=$($o.wall_s)s"
  "  engine: $($o.engine_summary)"
  "  decode: $($o.decode_stats)"
  # the natural arm is done -> the GPU is free -> start the two 500K acceptance arms
  & D:\PolyStrata\gpu\gpu-lock.ps1 -Action renew -Owner lane-perf500k -Minutes 24 | Out-Null
  $r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File D:\perf500k\seq500k-iq3m.ps1'; CurrentDirectory = 'D:\perf500k' }
  "500K IQ3M arms launched pid=$($r.ProcessId)"
} else {
  'natural arm still running; nothing launched'
  Get-CimInstance Win32_Process -Filter "Name='strata-poly.exe'" | Select-Object ProcessId,@{n='mb';e={[math]::Round($_.WorkingSetSize/1MB,0)}} | Format-Table -AutoSize
}
