param(
  [string]$Owner = 'lane-perf500k',
  [int]$Minutes = 24
)
$ProgressPreference = 'SilentlyContinue'
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action status
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action acquire -Owner $Owner -Purpose 'PolyStrata-500k baseline+decode-stats' -Minutes $Minutes -Port 8091
